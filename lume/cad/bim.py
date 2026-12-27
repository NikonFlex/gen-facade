"""IFC4 STEP с явными телами, вырезами, заполнениями и структурой проекта."""

import hashlib
from dataclasses import dataclass, field

from lume.cad.model import Part, Triangle, transform
from lume.cad.solids import Solid
from lume.contracts.base import Transform4x4

_HEADER = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [ReferenceView_V1.2]'),'2;1');
FILE_NAME('model.ifc','1970-01-01T00:00:00',('LUME'),('LUME'),'LUME','LUME','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
"""
_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"
_TYPES = {
    Part.WALL: ("IFCWALL", ".NOTDEFINED."),
    Part.DOOR: ("IFCDOOR", "$,$,.DOOR.,.NOTDEFINED.,$"),
    Part.WINDOW: ("IFCWINDOW", "$,$,.WINDOW.,.NOTDEFINED.,$"),
    Part.ROOF: ("IFCROOF", ".NOTDEFINED."),
    Part.STACK: ("IFCBUILDINGELEMENTPROXY", ".NOTDEFINED."),
    Part.DETAIL: ("IFCBUILDINGELEMENTPROXY", ".NOTDEFINED."),
}


def _guid(key: str) -> str:
    n = int.from_bytes(hashlib.sha256(key.encode()).digest()[:16])
    return "".join(_ALPHABET[(n >> (6 * i)) & 63] for i in reversed(range(22)))


def _label(name: str) -> str:
    return "'\\X2\\" + name.encode("utf-16be").hex().upper() + "\\X0\\'"


@dataclass
class _Step:
    matrix: Transform4x4
    lines: list[str] = field(default_factory=list)

    def add(self, body: str) -> str:
        ref = f"#{len(self.lines) + 1}"
        self.lines.append(f"{ref}={body};")
        return ref

    def root(self, kind: str, key: str, tail: str) -> str:
        return self.add(f"{kind}('{_guid(kind + key)}',$,{_label(key)},$,{tail})")

    def setup(self) -> tuple[str, str, str]:
        origin = self.add("IFCCARTESIANPOINT((0.,0.,0.))")
        axes = self.add(f"IFCAXIS2PLACEMENT3D({origin},$,$)")
        placement = self.add(f"IFCLOCALPLACEMENT($,{axes})")
        context = self.add(f"IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-6,{axes},$)")
        unit = self.add("IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.)")
        units = self.add(f"IFCUNITASSIGNMENT(({unit}))")
        project = self.root("IFCPROJECT", "LUME", f"$,$,$,({context}),{units}")
        building = self.root("IFCBUILDING", "House", f"$,{placement},$,$,.ELEMENT.,$,$,$")
        self.root("IFCRELAGGREGATES", "Project", f"{project},({building})")
        return context, placement, building

    def body(self, context: str, faces: tuple[Triangle, ...], color: str = "") -> str:
        indices = {}
        coords = []
        for face in faces:
            for p in face:
                if p not in indices:
                    coords.append(str(transform(self.matrix, p)).upper())
                    indices[p] = len(coords)
        triangles = ",".join(str(tuple(indices[p] for p in face)) for face in faces)
        points = self.add("IFCCARTESIANPOINTLIST3D((" + ",".join(coords) + "))")
        mesh = self.add(f"IFCTRIANGULATEDFACESET({points},$,$,({triangles}),$)")
        if color:
            rgb = ",".join(f"{c / 255:.6f}" for c in bytes.fromhex(color[1:]))
            tint = self.add(f"IFCCOLOURRGB($,{rgb})")
            style = self.add(f"IFCSURFACESTYLESHADING({tint},0.)")
            face_style = self.add(f"IFCSURFACESTYLE($,.BOTH.,({style}))")
            self.add(f"IFCSTYLEDITEM({mesh},({face_style}),$)")
        rep = self.add(f"IFCSHAPEREPRESENTATION({context},'Body','Tessellation',({mesh}))")
        return self.add(f"IFCPRODUCTDEFINITIONSHAPE($,$,({rep}))")


def ifc(parts: list[Solid], matrix: Transform4x4) -> bytes:
    step = _Step(matrix)
    context, placement, building = step.setup()
    elements = {}
    for part in parts:
        body = step.body(context, part.faces, part.color)
        kind, extra = _TYPES[part.kind]
        product = step.root(kind, part.name, f"$,{placement},{body},$,{extra}")
        elements[part.name] = product
        if part.void:
            cut = step.body(context, part.void)
            opening = step.root("IFCOPENINGELEMENT", part.name, f"$,{placement},{cut},$,.OPENING.")
            step.root("IFCRELVOIDSELEMENT", part.name, f"{elements[part.parent]},{opening}")
            step.root("IFCRELFILLSELEMENT", part.name, f"{opening},{product}")
    members = ",".join(elements.values())
    step.root("IFCRELCONTAINEDINSPATIALSTRUCTURE", "Elements", f"({members}),{building}")
    return (_HEADER + "\n".join(step.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n").encode()

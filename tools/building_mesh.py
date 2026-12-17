"""Blender 4.3.2 --background --python tools/building_mesh.py -- ADDON_PARENT OUT."""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy


def props(cls, **values):
    if not hasattr(bpy.types.Scene, cls.__name__):
        setattr(bpy.types.Scene, cls.__name__, bpy.props.PointerProperty(type=cls))
    p = getattr(bpy.context.scene, cls.__name__)
    for key, value in values.items():
        setattr(p, key, value)
    return p


def select(obj, predicate):
    bpy.ops.mesh.select_all(action="DESELECT")
    mesh = bmesh.from_edit_mesh(obj.data)
    for face in mesh.faces:
        if predicate(face):
            face.select_set(True)
    bmesh.update_edit_mesh(obj.data)


def finished(result):
    if result != {"FINISHED"}:
        raise RuntimeError(f"building_tools: {result}")


def build(width, depth, levels, kind):
    from building_tools.btools.building import floor, floorplan, roof, window
    from building_tools.btools.utils import get_selected_face_dimensions

    ctx = bpy.context
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    plan = props(floorplan.FloorplanProperty, width=width, length=depth)
    obj = floorplan.floorplan_ops.build(ctx, plan)
    ctx.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    storey = props(floor.FloorProperty, floor_count=levels, floor_height=3, add_slab=False)
    finished(floor.floor_ops.build(ctx, storey))

    def entry(face):
        return face.normal.y < -0.99 and face.calc_center_median().z < storey.floor_height

    select(obj, entry)
    finished(bpy.ops.btools.add_door())
    select(obj, lambda f: abs(f.normal.z) < 0.01 and f.calc_area() > 15 and not entry(f))
    windows = props(window.WindowProperty)
    windows.init(get_selected_face_dimensions(ctx))
    windows.array.count = round(depth / 3)
    finished(window.window_ops.build(ctx, windows))
    top = levels * storey.floor_height
    select(obj, lambda f: f.normal.z > 0.99 and f.calc_center_median().z > top - 0.01)
    finished(roof.roof_ops.build(ctx, props(roof.RoofProperty, type=kind)))
    return obj


def component(face, groups, frame):
    seen = {face}
    todo = [face]
    while todo:
        for edge in todo.pop().edges:
            for other in edge.link_faces:
                if other not in seen and groups[other] is frame:
                    seen.add(other)
                    todo.append(other)
    return [tuple(v.co) for f in seen for v in f.verts]


def extract(obj):
    from building_tools.btools.building.materialgroup import MaterialGroup

    mesh = bmesh.from_edit_mesh(obj.data)
    layer = mesh.faces.layers.int[".bt_material_group_index"]
    names = {m.index: MaterialGroup[m.name.upper()] for m in obj.bt_materials}
    groups = {f: names.get(f[layer]) for f in mesh.faces}
    walls = [tuple(v.co) for f, name in groups.items()
             if name is MaterialGroup.WALLS for v in f.verts]
    panels = [dict(kind=name.name.lower(), normal=tuple(f.normal),
                   points=component(f, groups, MaterialGroup.FRAME))
              for f, name in groups.items() if name in (MaterialGroup.DOOR, MaterialGroup.WINDOW)]
    slope = max(math.degrees(math.acos(min(1, f.normal.z)))
                for f, name in groups.items() if name is MaterialGroup.ROOF and f.normal.z > 0)
    return dict(walls=walls, panels=panels, pitch=slope)


def main(parent, out):
    sys.path.insert(0, str(parent))
    import building_tools

    building_tools.register()
    out.mkdir(parents=True, exist_ok=False)
    for w, d in ((9, 7), (11, 8), (13, 9)):
        for levels in (1, 2):
            for kind in ("FLAT", "HIP"):
                obj = build(w, d, levels, kind)
                data = extract(obj)
                data.update(levels=levels, roof=kind.lower())
                stem = out / f"{w}-{d}-{levels}-{kind}"
                stem.with_suffix(".json").write_text(json.dumps(data))
                bpy.ops.object.mode_set(mode="OBJECT")
                bpy.ops.wm.save_as_mainfile(filepath=str(stem.with_suffix(".blend")))


if __name__ == "__main__":
    main(*map(Path, sys.argv[sys.argv.index("--") + 1:]))

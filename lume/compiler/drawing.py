"""Декодирование выбранных токенов. SVG и JSON имеют один метрический источник."""

import hashlib
from collections.abc import Mapping
from enum import StrEnum
from xml.etree import ElementTree

from pydantic import BaseModel

from lume import contracts, geometry
from lume.compiler import elevation
from lume.compiler.bindings import wall_lengths
from lume.compiler.detailing import layout
from lume.compiler.graph import Compilation
from lume.compiler.layout import SheetOptions
from lume.contracts import OpeningShape
from lume.contracts.base import FROZEN_CONFIG


class _WarningCode(StrEnum):
    PARTITION = "fixed_in_forbidden_zone"


def _walls(compiled: Compilation) -> tuple[contracts.Wall2DRecord, ...]:
    ctx = compiled.context
    lengths = wall_lengths(ctx.plan)
    eaves = {w.wing_id: w.eave_height_m for w in ctx.plan.wings}
    attic = {r.wing_id: r.rise_mm / 1000 if r.has_attic else 0 for r in ctx.scene.roofs}
    return tuple(
        contracts.Wall2DRecord(
            wall_id=w.wall_id,
            width_m=lengths[w.wall_id],
            height_m=eaves[w.wing_id] + attic[w.wing_id],
        )
        for w in ctx.plan.walls
    )


def _items(
    compiled: Compilation, path: Mapping[str, int], catalog
) -> tuple[contracts.SheetItemRecord, ...]:
    return (
        tuple(
            contracts.SheetItemRecord(
                item_id=s.frame.opening_id,
                style_evidence=contracts.StyleEvidence.INFERRED,
                label=s.pool[path[k]].shape.value,
            )
            for k, s in compiled.slots.items()
        )
        + catalog
    )


# Нормированные контуры в локальных координатах слота, Y вверх.
_RECT = "M0 0 H1 V1 H0 Z"
_ELLIPSE = "M0 .5 A.5 .5 0 1 0 1 .5 A.5 .5 0 1 0 0 .5 Z"
_OUTLINES = {
    OpeningShape.RECTANGULAR: _RECT,
    OpeningShape.FRENCH: _RECT,
    OpeningShape.ARCHED: "M0 0 H1 V.5 A.5 .5 0 0 1 0 .5 Z",
    OpeningShape.SEGMENTAL: "M0 0 H1 V.8 A.5 .2 0 0 1 0 .8 Z",
    OpeningShape.TRAPEZOID: "M0 0 H1 L.8 1 H.2 Z",
    OpeningShape.TRIANGULAR: "M0 0 H1 L.5 1 Z",
    OpeningShape.ROUND: _ELLIPSE,
    OpeningShape.OVAL: _ELLIPSE,
}


def _outlines(root: ElementTree.Element) -> None:
    defs = ElementTree.SubElement(root, "defs")
    for shape, path in _OUTLINES.items():
        clip = ElementTree.SubElement(
            defs, "clipPath", id=shape.value, clipPathUnits="objectBoundingBox"
        )
        ElementTree.SubElement(clip, "path", d=path)


class Drawing(BaseModel):
    model_config = FROZEN_CONFIG

    details: contracts.FacadeDetailPlan
    plan: contracts.PlanIR
    sheet: contracts.FacadeSheet
    shapes: tuple[OpeningShape, ...]
    palette: contracts.PaletteSpec
    z_floor0_abs_m: float

    def _wall(self, root: ElementTree.Element, wall: contracts.Wall2DRecord, x: float) -> None:
        group = ElementTree.SubElement(root, "g", transform=f"translate({x} 0) scale(1 -1)")
        elevation.layers(group, self.details, wall.wall_id)
        parts = {d.opening_id: d for d in self.details.opening_details}
        for op in self.plan.openings:
            if op.wall_id == wall.wall_id:
                self._opening(group, op, parts[op.opening_id])
        elevation.attached(group, self.details, wall.wall_id)

    def _opening(self, group, op, detail):
        elevation.surround(group, op, detail)
        shape = detail.shape
        clip = elevation.window_clip(group, op, detail)
        attributes = {
            "data-opening": op.opening_id,
            "data-wall": op.wall_id,
            "data-shape": shape.value,
            "clip-path": clip,
        }
        ElementTree.SubElement(
            group,
            "rect",
            attributes,
            x=str(op.offset_m),
            y=str(op.sill_m),
            width=str(op.width_m),
            height=str(op.height_m),
            fill=elevation.glass(self.palette.accent_color, detail.frame_color),
        )
        elevation.glazing(group, op, detail, clip)

    def svg(self) -> bytes:
        height, low = elevation.bounds(self.details)
        width = sum(w.width_m + 1 for w in self.sheet.walls_2d)
        root = ElementTree.Element(
            "svg",
            {
                "xmlns": "http://www.w3.org/2000/svg",
                "data-unit": "m",
                "viewBox": f"-1 {-height - 0.25} {width + 1} {height + 0.5 - low}",
            },
        )
        _outlines(root)
        x = 0.0
        for wall in self.sheet.walls_2d:
            self._wall(root, wall, x)
            x += wall.width_m + 1
        ElementTree.SubElement(
            root, "path", d=f"M-1 0 H{x - 1}", stroke="currentColor", **{"stroke-width": "0.015"}
        )
        ElementTree.SubElement(
            root, "text", x="-0.85", y="0.31", **{"font-size": "0.28"}
        ).text = "0.000"
        return ElementTree.tostring(root, encoding="utf-8")


def _meshes(scene: geometry.SceneBuild) -> tuple[contracts.Mesh3DRecord, ...]:
    return tuple(
        contracts.Mesh3DRecord(mesh_id=f.element_id, vertex_count=len(f.vertices_mm), face_count=1)
        for f in scene.surfaces
    )


def _warnings(compiled: Compilation, path: Mapping[str, int]) -> tuple[contracts.SheetWarning, ...]:
    return tuple(
        contracts.SheetWarning(
            code=_WarningCode.PARTITION,
            message=f"Проём плана {s.frame.opening_id} в запретной зоне",
        )
        for key, s in compiled.slots.items()
        if s.blocked[path[key]]
    )


def _identity(compiled, path, options):
    token = tuple(path[k] for k in compiled.domains)
    key = (
        compiled.graph.graph_id,
        token,
        options.roof_stacks,
        options.biome,
        sorted(options.door_kinds.items()),
        sorted(options.stack_bases.items()),
    )
    return hashlib.sha256(repr(key).encode()).hexdigest()[:24]


def draw(compiled: Compilation, path: Mapping[str, int], options: SheetOptions) -> Drawing:
    ctx = compiled.context
    scene = ctx.scene.scene
    plan, details, catalog = layout(compiled, path, options)
    sheet = contracts.FacadeSheet(
        sheet_id=_identity(compiled, path, options),
        roof_kind=scene.roof_kind,
        walls_2d=_walls(compiled),
        meshes_3d=_meshes(ctx.scene),
        items=_items(compiled, path, catalog),
        warnings=_warnings(compiled, path),
        removed_decor_reasons=tuple(
            f"{r.target_id} #{r.catalog_item_id} {r.reason}" for r in details.removed_decor
        ),
        biome=options.biome,
        roof_stacks=options.roof_stacks,
    )
    return Drawing(
        plan=plan,
        details=details,
        sheet=sheet,
        shapes=tuple(s.pool[path[k]].shape for k, s in compiled.slots.items()),
        palette=ctx.spec.palette,
        z_floor0_abs_m=scene.z_floor0_abs_m,
    )

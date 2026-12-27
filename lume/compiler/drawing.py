"""Декодирование выбранных токенов. SVG и JSON имеют один метрический источник."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from xml.etree import ElementTree

from pydantic import BaseModel

from lume import contracts, geometry
from lume.compiler.bindings import wall_lengths
from lume.compiler.graph import Compilation
from lume.contracts import OpeningShape
from lume.contracts.base import FROZEN_CONFIG


class _WarningCode(StrEnum):
    PARTITION = "fixed_in_forbidden_zone"


@dataclass(frozen=True, slots=True)
class SheetOptions:
    roof_stacks: tuple[contracts.RoofStackRecord, ...] = ()
    biome: contracts.PresentationBiome = contracts.PresentationBiome.TEMPERATE_MEADOW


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


def _plan(compiled: Compilation, path: Mapping[str, int]) -> contracts.PlanIR:
    choices = tuple(
        geometry.Placement(slot_id=k, candidate_id=s.pool[path[k]].candidate_id)
        for k, s in compiled.slots.items()
    )
    openings = geometry.decode_openings(compiled.context.lattice, choices)
    # У фиксированных окон проверка 1e-8 пройдена на входе. Исключаем ошибку
    # (offset + width/2) - width/2 и сохраняем исходное значение вплоть до бита.
    exact = tuple(
        s.fixed if s.fixed is not None else o
        for s, o in zip(compiled.slots.values(), openings, strict=True)
    )
    return compiled.context.plan.model_copy(update={"openings": exact})


def _items(compiled: Compilation, path: Mapping[str, int]) -> tuple[contracts.SheetItemRecord, ...]:
    return tuple(
        contracts.SheetItemRecord(
            item_id=s.frame.opening_id,
            style_evidence=contracts.StyleEvidence.INFERRED,
            label=s.pool[path[k]].shape.value,
        )
        for k, s in compiled.slots.items()
    )


def _color(color: contracts.OklchColor) -> str:
    return f"oklch({color.lightness} {color.chroma} {color.hue_deg})"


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

    plan: contracts.PlanIR
    sheet: contracts.FacadeSheet
    shapes: tuple[OpeningShape, ...]
    palette: contracts.PaletteSpec
    z_floor0_abs_m: float

    def _wall(self, root: ElementTree.Element, wall: contracts.Wall2DRecord, x: float) -> None:
        group = ElementTree.SubElement(root, "g", transform=f"translate({x} 0) scale(1 -1)")
        ElementTree.SubElement(
            group,
            "rect",
            width=str(wall.width_m),
            height=str(wall.height_m),
            fill=_color(self.palette.primary_color),
        )
        for op, shape in zip(self.plan.openings, self.shapes, strict=True):
            if op.wall_id == wall.wall_id:
                attributes = {
                    "data-opening": op.opening_id,
                    "data-wall": op.wall_id,
                    "data-shape": shape.value,
                    "clip-path": f"url(#{shape.value})",
                }
                ElementTree.SubElement(
                    group,
                    "rect",
                    attributes,
                    x=str(op.offset_m),
                    y=str(op.sill_m),
                    width=str(op.width_m),
                    height=str(op.height_m),
                    fill=_color(self.palette.accent_color),
                )

    def svg(self) -> bytes:
        height = max(w.height_m for w in self.sheet.walls_2d)
        width = sum(w.width_m + 1 for w in self.sheet.walls_2d)
        root = ElementTree.Element(
            "svg",
            {
                "xmlns": "http://www.w3.org/2000/svg",
                "data-unit": "m",
                "viewBox": f"-1 {-height - 0.25} {width + 1} {height + 0.75}",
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


def draw(compiled: Compilation, path: Mapping[str, int], options: SheetOptions) -> Drawing:
    ctx = compiled.context
    scene = ctx.scene.scene
    token = tuple(path[k] for k in compiled.domains)
    key = (compiled.graph.graph_id, token, options)
    sheet = contracts.FacadeSheet(
        sheet_id=hashlib.sha256(repr(key).encode()).hexdigest()[:24],
        roof_kind=scene.roof_kind,
        walls_2d=_walls(compiled),
        meshes_3d=_meshes(ctx.scene),
        items=_items(compiled, path),
        warnings=_warnings(compiled, path),
        removed_decor_reasons=(),
        biome=options.biome,
        roof_stacks=options.roof_stacks,
    )
    return Drawing(
        plan=_plan(compiled, path),
        sheet=sheet,
        shapes=tuple(s.pool[path[k]].shape for k, s in compiled.slots.items()),
        palette=ctx.spec.palette,
        z_floor0_abs_m=scene.z_floor0_abs_m,
    )

"""Измеренный фасадный лист. Высоты отсчитываются от земли, смещения от начала стены."""

import math
from typing import Self

from pydantic import BaseModel, Field, PositiveFloat, model_validator

from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.detailing import TrimKind
from lume.contracts.enums import (
    BuildingKind,
    ContourShape,
    InputFormat,
    OpeningShape,
    PlanMode,
    RoofKind,
    RoofStackKind,
    ScaleOrigin,
)
from lume.contracts.inputs import (
    HouseSpec,
    OklchColor,
    PlanIR,
    PlanOpening,
    Point2D,
    WallSegment,
    WingSpec,
)
from lume.contracts.style_palettes import get_style_rule
from lume.data.records import Digest, Identifier


class DrawingBox(BaseModel):
    model_config = FROZEN_CONFIG

    x_m: float
    y_m: float
    width_m: PositiveFloat
    height_m: PositiveFloat


class StackMark(DrawingBox):
    kind: RoofStackKind


class OpeningMark(PlanOpening):
    storey: int = Field(ge=1, le=2, strict=True)
    shape: OpeningShape = OpeningShape.RECTANGULAR
    is_door: bool = False
    trim_kind: TrimKind = TrimKind.NONE
    trim_width_m: PositiveFloat | None = None
    trim_color: OklchColor | None = None


class FacadeMarkupSheet(BaseModel):
    """Развёртки стен одного объёма с общим карнизом и профилем крыши в метрах."""

    model_config = FROZEN_CONFIG

    sheet_id: Identifier
    image_sha256: Digest
    walls: tuple[WallSegment, ...] = Field(min_length=1)
    openings: tuple[OpeningMark, ...] = ()
    full_storeys: int = Field(ge=1, le=2, strict=True)
    has_attic: bool = False
    style_profile_id: int = Field(default=1, ge=1, le=24)
    plinth_height_m: float = Field(default=0, ge=0)
    eave_height_m: PositiveFloat
    ridge_height_m: PositiveFloat
    roof_kind: RoofKind
    roof_contour: tuple[Point2D, ...] = Field(min_length=2)
    porch_under_roof: bool = False
    porch: DrawingBox | None = None
    canopy: DrawingBox | None = None
    stacks: tuple[StackMark, ...] = ()
    skylights: tuple[DrawingBox, ...] = ()
    dormers: tuple[DrawingBox, ...] = ()
    wall_color: OklchColor
    roof_color: OklchColor | None = None
    frame_color: OklchColor | None = None

    @model_validator(mode="after")
    def check_geometry(self) -> Self:
        flat = self.roof_kind is RoofKind.FLAT
        if self.plinth_height_m >= self.eave_height_m:
            raise ValueError("Цоколь достигает карниза")
        rise = self.ridge_height_m - self.eave_height_m
        valid_profile = rise == 0 and not self.has_attic if flat else rise > 0
        if not valid_profile:
            raise ValueError("Подъём конька или мансарда не соответствуют типу кровли")
        levels = [p.y for p in self.roof_contour]
        if (
            min(levels) != self.eave_height_m
            or max(levels) != self.ridge_height_m
            or len({p.x for p in self.roof_contour}) < 2
        ):
            raise ValueError("Профиль кровли расходится с отметками")
        _check_openings(self)
        return self


def _check_openings(sheet: FacadeMarkupSheet) -> None:
    lengths = {w.wall_id: math.hypot(w.end.x - w.start.x, w.end.y - w.start.y) for w in sheet.walls}
    if len(lengths) != len(sheet.walls) or not all(0 < n < math.inf for n in lengths.values()):
        raise ValueError("Повтор или вырожденная стена")
    if len({o.opening_id for o in sheet.openings}) != len(sheet.openings):
        raise ValueError("Повтор проёма")
    for item in sheet.openings:
        if (
            item.wall_id not in lengths
            or item.offset_m + item.width_m > lengths[item.wall_id] + 1e-9
        ):
            raise ValueError("Проём вне стены")
        if (
            item.storey > sheet.full_storeys
            or item.sill_m + item.height_m > sheet.eave_height_m + 1e-9
        ):
            raise ValueError("Проём выше этажа или карниза")


_ROOFS = {
    RoofKind.FLAT: "плоская",
    RoofKind.HIP: "вальмовая",
    RoofKind.GABLE: "двускатная",
    RoofKind.SHED: "односкатная",
    RoofKind.MANSARD: "мансардная",
    RoofKind.HALF_HIP: "полувальмовая",
}


def synthesize_brief_from_markup(sheet: FacadeMarkupSheet) -> str:
    doors = sum(o.is_door for o in sheet.openings)
    parts = [
        f"Полных этажей — {sheet.full_storeys}, карниз на высоте {sheet.eave_height_m:g} м.",
        f"Крыша {_ROOFS[sheet.roof_kind]}.",
        f"На листе окон — {len(sheet.openings) - doors}, дверей — {doors}.",
    ]
    if sheet.roof_kind is not RoofKind.FLAT:
        parts.append(f"Конёк на высоте {sheet.ridge_height_m:g} м.")
    if sheet.porch_under_roof:
        parts.append("Крыльцо под кровлей.")
    if sheet.has_attic:
        parts.append("Есть мансарда.")
    counts = {
        "Дымовых труб": sum(s.kind is RoofStackKind.CHIMNEY for s in sheet.stacks),
        "Вентиляционных труб": sum(s.kind is RoofStackKind.VENT_SHAFT for s in sheet.stacks),
        "Мансардных окон": len(sheet.skylights),
        "Слуховых окон": len(sheet.dormers),
        "Проёмов с наличниками": sum(o.trim_kind is not TrimKind.NONE for o in sheet.openings),
        "Арочных проёмов": sum(o.shape is OpeningShape.ARCHED for o in sheet.openings),
    }
    parts.extend(f"{label} — {n}." for label, n in counts.items() if n)
    return " ".join(parts)


def _spec(sheet: FacadeMarkupSheet) -> HouseSpec:
    """Материалы, доли и фактура по профилю. Измеренные цвета имеют приоритет."""
    rule = get_style_rule(sheet.style_profile_id)
    palette = rule.palette.model_copy(
        update={
            "primary_color": sheet.wall_color,
            "secondary_color": sheet.roof_color or rule.palette.secondary_color,
            "accent_color": sheet.frame_color or rule.palette.accent_color,
        }
    )
    return HouseSpec(
        house_id=sheet.sheet_id,
        full_storeys=sheet.full_storeys,
        has_attic=sheet.has_attic,
        style_profile_id=sheet.style_profile_id,
        palette=palette,
        texture=rule.texture,
        photo_reference_sha256=sheet.image_sha256,
        selected_catalog_item_ids=(),
        user_overrides=(),
    )


def markup_to_plan_and_spec(sheet: FacadeMarkupSheet) -> tuple[PlanIR, HouseSpec]:
    wings = tuple(
        WingSpec(
            wing_id=wing,
            full_storeys=sheet.full_storeys,
            has_attic=sheet.has_attic,
            eave_height_m=sheet.eave_height_m,
        )
        for wing in dict.fromkeys(w.wing_id for w in sheet.walls)
    )
    openings = tuple(
        PlanOpening.model_validate(o.model_dump(include=set(PlanOpening.model_fields)))
        for o in sheet.openings
    )
    return PlanIR(
        plan_id=sheet.sheet_id,
        input_format=InputFormat.METRIC_JSON,
        mode=PlanMode.WITH_OPENINGS if openings else PlanMode.BLANK_CUBE,
        contour_shape=ContourShape.COMPLEX,
        scale_origin=ScaleOrigin.METRIC_NATIVE,
        building_kind=BuildingKind.COTTAGE,
        wings=wings,
        walls=sheet.walls,
        openings=openings,
        forbidden_zones_floor1=(),
    ), _spec(sheet)

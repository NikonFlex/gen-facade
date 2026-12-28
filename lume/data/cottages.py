"""Коттеджи с прямоугольными крыльями. Улица вдоль южной стены."""

import hashlib
from functools import cache
from typing import NamedTuple

import numpy

from lume.contracts import (
    BuildingKind,
    ContourShape,
    HouseSpec,
    InputFormat,
    MaterialKind,
    OklchColor,
    PaletteSpec,
    PlanIR,
    PlanMode,
    PlanOpening,
    Point2D,
    Rng,
    ScaleOrigin,
    SiteIR,
    SiteProvenance,
    TextureOrientation,
    TextureSpec,
    WallSegment,
    WingRole,
    WingSpec,
)
from lume.contracts.detailing import TrimKind
from lume.contracts.style_palettes import get_style_rule
from lume.contracts.style_registry import (
    CellEvidenceCode,
    load_style_registry,
    resolve_profile_recipe,
)
from lume.data.records import Recipe, Template

STOREY_M = 3
FRONT = "wall-0"


class Projection(NamedTuple):
    width: int
    depth: int
    # -1 у западного края, 0 по центру, 1 у восточного края.
    anchor: int


class Layout(NamedTuple):
    shape: ContourShape
    minimum_width: int
    projections: tuple[Projection, ...]


# Северные выступы перечислены с востока на запад.
_LAYOUTS = {
    Template.RECTANGLE: Layout(ContourShape.RECTANGLE, 8, ()),
    Template.L: Layout(ContourShape.L_SHAPE, 10, (Projection(5, 6, 1),)),
    Template.T: Layout(ContourShape.COMPLEX, 10, (Projection(6, 5, 0),)),
    Template.U: Layout(ContourShape.U_SHAPE, 12, (Projection(4, 5, 1), Projection(4, 5, -1))),
    Template.BAY: Layout(ContourShape.COMPLEX, 8, (Projection(4, 1, 0),)),
    Template.EXTENSION: Layout(ContourShape.COMPLEX, 10, (Projection(6, 4, -1),)),
}


class Dimensions(NamedTuple):
    width: float
    depth: float
    pitch: float


# Длинная сторона габарита 59 ручных TRAIN, квантильный профиль в метрах.
# Измерение и границы применимости — docs/gf936/proportions.md.
_QUANTILES = (0, 0.1, 0.25, 0.5, 0.75, 0.9, 1)
_LONG_SIDE_M = (6, 8.43, 9.10, 11.07, 13.35, 14.73, 16)


def studio_dimensions(recipe: Recipe, rng: Rng, garage: bool) -> Dimensions:
    # У двух крыльев П-плана остаётся открытый двор. Эркер и терраса
    # требуют не менее четырёх метров задней стены под выход и окна.
    low = max(_LAYOUTS[recipe.template].minimum_width, 11 if garage else 8)
    # Выборка из допустимой части распределения без скопления у минимума.
    start = float(numpy.interp(low, _LONG_SIDE_M, _QUANTILES))
    q = start + (1 - start) * _draw(rng)
    width = round(float(numpy.interp(q, _QUANTILES, _LONG_SIDE_M)), 1)
    # Конёк вдоль улицы, торцевые окна мансарды выходят на боковые стены.
    pitch = 3 + 0.15 * int(3 * _draw(rng))
    # Для широкого остекления предпочтителен вытянутый объём, для окон
    # с наличниками — компактный. Сравнение до дорогой трассировки лучей.
    rule = get_style_rule(recipe.style_profile_id)
    aspect = 1.53 if rule.trim_kind is TrimKind.NONE else 1.33
    depths = (8 + round((min(width, 12) - 8) * _draw(rng), 1) for _ in range(3))
    depth = min(depths, key=lambda d: abs(width / d - aspect))
    return Dimensions(width, depth, pitch)


def _wing(name: str, role: WingRole, levels: int, attic: bool, pitch: float) -> WingSpec:
    return WingSpec(
        wing_id=name, role=role, full_storeys=levels, has_attic=attic, eave_height_m=levels * pitch
    )


def _outline(
    recipe: Recipe, size: Dimensions
) -> tuple[tuple[WingSpec, ...], tuple[WallSegment, ...]]:
    half, depth = size.width / 2, size.depth
    main = _wing("main", WingRole.MAIN, recipe.full_storeys, recipe.has_attic, size.pitch)
    wings = [main]
    walls: list[WallSegment] = []
    cursor = Point2D(x=-half, y=0)

    def edge(x: float, y: float, wing: WingSpec) -> None:
        nonlocal cursor
        end = Point2D(x=x, y=y)
        if end != cursor:
            walls.append(
                WallSegment(
                    wall_id=f"wall-{len(walls)}", wing_id=wing.wing_id, start=cursor, end=end
                )
            )
            cursor = end

    edge(half, 0, main)
    edge(half, depth, main)
    for i, part in enumerate(_LAYOUTS[recipe.template].projections):
        levels = 1 if recipe.template is Template.EXTENSION else recipe.full_storeys
        wing = _wing(f"rear-{i}", WingRole.REAR, levels, False, size.pitch)
        # Боковые крылья примыкают к краям дома, центральные остаются на оси.
        center = part.anchor * (half - part.width / 2)
        left, right = center - part.width / 2, center + part.width / 2
        wings.append(wing)
        edge(right, depth, main)
        edge(right, depth + part.depth, wing)
        edge(left, depth + part.depth, wing)
        edge(left, depth, wing)
    edge(-half, depth, main)
    edge(-half, 0, main)
    return tuple(wings), tuple(walls)


def _openings(levels: int) -> tuple[PlanOpening, ...]:
    entrance = PlanOpening(
        opening_id="door",
        wall_id=FRONT,
        offset_m=6.5,
        width_m=1,
        sill_m=0,
        height_m=2.1,
        is_main_entrance=True,
    )
    windows = [
        PlanOpening(
            opening_id=f"window-{level}-{offset:02d}",
            wall_id=FRONT,
            offset_m=offset,
            width_m=1.5,
            sill_m=level * STOREY_M + 0.9,
            height_m=1.2,
            is_main_entrance=False,
        )
        for level in range(levels)
        for offset in (2, 10)
    ]
    return (entrance, *windows)


def _draw(rng: Rng) -> float:
    draw = rng.random()
    if not 0 <= draw < 1:
        raise ValueError("Ожидалось число из [0, 1)")
    return draw


def cottage_plan(recipe: Recipe, rng: Rng) -> PlanIR:
    size = Dimensions(14, 9 + round(2 * _draw(rng), 3), STOREY_M)
    return plan_for_size(recipe, size, _openings(recipe.full_storeys))


def plan_for_size(
    recipe: Recipe, size: Dimensions, openings: tuple[PlanOpening, ...] = ()
) -> PlanIR:
    wings, walls = _outline(recipe, size)
    return PlanIR(
        plan_id=f"cottage-{recipe.template}",
        input_format=InputFormat.METRIC_JSON,
        mode=PlanMode.WITH_OPENINGS if openings else PlanMode.BLANK_CUBE,
        contour_shape=_LAYOUTS[recipe.template].shape,
        scale_origin=ScaleOrigin.METRIC_NATIVE,
        building_kind=BuildingKind.COTTAGE,
        wings=wings,
        walls=walls,
        openings=openings,
        forbidden_zones_floor1=(),
    )


def flat_site() -> SiteIR:
    corners = ((-14, -6), (14, -6), (14, 23), (-14, 23))
    parcel = tuple(Point2D(x=x, y=y) for x, y in corners)
    return SiteIR(
        site_id="synthetic-flat",
        provenance=SiteProvenance.ASSUMED_FLAT_FREE,
        parcel_polygon=parcel,
        street_red_line=parcel[:2],
        fence_segments=(),
        street_setback_m=6,
        neighbor_setback_m=3,
        lat_deg=60,
        lon_deg=30,
        north_azimuth_deg=0,
        terrain_samples=(),
        neighbors=(),
        trees=(),
        view_zones=(),
    )


@cache
def _selection(profile: int) -> tuple[int, ...]:
    registry = load_style_registry()
    entries = resolve_profile_recipe(registry, profile)
    catalog = {item.item_id: item for item in registry.items}
    priority = (
        CellEvidenceCode.ATTESTED_E,
        CellEvidenceCode.ATTESTED_V,
        CellEvidenceCode.HYPOTHESIS_H,
        CellEvidenceCode.UNATTESTED,
    )
    chosen: set[int] = set()
    for entry in sorted(entries, key=lambda e: priority.index(e.evidence)):
        item = catalog[entry.item_id]
        if entry.enabled and chosen.isdisjoint(item.excludes):
            chosen.add(entry.item_id)
    # В реестре зависимости одноуровневые. Не включаем неподтверждённую основу.
    return tuple(i for i in sorted(chosen) if chosen.issuperset(catalog[i].requires))


def house_spec(recipe: Recipe, rng: Rng) -> HouseSpec:
    hue = 360 * _draw(rng)
    palette = PaletteSpec(
        primary_pct=60,
        secondary_pct=30,
        accent_pct=10,
        primary_color=OklchColor(lightness=0.82, chroma=0.03, hue_deg=hue),
        secondary_color=OklchColor(lightness=0.56, chroma=0.05, hue_deg=hue),
        accent_color=OklchColor(lightness=0.4, chroma=0.06, hue_deg=(hue + 180) % 360),
        primary_material=MaterialKind.PLASTER,
        secondary_material=MaterialKind.TIMBER_CLADDING,
        accent_material=MaterialKind.BRICK,
    )
    texture = TextureSpec.model_validate(
        dict(pitch_m=0.2, orientation=TextureOrientation.HORIZONTAL, corner_phase_m=0)
    )
    return HouseSpec(
        house_id=f"synthetic-{recipe.template}",
        full_storeys=recipe.full_storeys,
        has_attic=recipe.has_attic,
        style_profile_id=recipe.style_profile_id,
        palette=palette,
        texture=texture,
        photo_reference_sha256=hashlib.sha256(b"").hexdigest(),
        selected_catalog_item_ids=_selection(recipe.style_profile_id),
        user_overrides=(),
    )

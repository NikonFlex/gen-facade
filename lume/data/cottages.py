"""Коттеджи с прямоугольными крыльями. Улица вдоль южной стены."""

import hashlib
from functools import cache
from typing import NamedTuple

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
    WingSpec,
)
from lume.contracts.style_registry import (
    CellEvidenceCode,
    load_style_registry,
    resolve_profile_recipe,
)
from lume.data.records import Recipe, Template

STOREY_M = 3
FRONT = "wall-0"


class Projection(NamedTuple):
    left: int
    right: int
    depth: int


# X относительно центра дома. Северные выступы перечислены с востока на запад.
_LAYOUTS: dict[Template, tuple[ContourShape, tuple[Projection, ...]]] = {
    Template.RECTANGLE: (ContourShape.RECTANGLE, ()),
    Template.L: (ContourShape.L_SHAPE, (Projection(2, 7, 6),)),
    Template.T: (ContourShape.COMPLEX, (Projection(-3, 3, 5),)),
    Template.U: (ContourShape.U_SHAPE, (Projection(3, 7, 5), Projection(-7, -3, 5))),
    Template.BAY: (ContourShape.COMPLEX, (Projection(-2, 2, 1),)),
    Template.EXTENSION: (ContourShape.COMPLEX, (Projection(-7, -1, 4),)),
}


def _wing(name: str, levels: int, attic: bool) -> WingSpec:
    return WingSpec(
        wing_id=name, full_storeys=levels, has_attic=attic, eave_height_m=levels * STOREY_M
    )


def _outline(recipe: Recipe, depth: float) -> tuple[tuple[WingSpec, ...], tuple[WallSegment, ...]]:
    wings = [_wing("main", recipe.full_storeys, recipe.has_attic)]
    walls: list[WallSegment] = []
    cursor = Point2D(x=-7, y=0)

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

    edge(7, 0, wings[0])
    edge(7, depth, wings[0])
    for i, part in enumerate(_LAYOUTS[recipe.template][1]):
        levels = 1 if recipe.template is Template.EXTENSION else recipe.full_storeys
        wing = _wing(f"rear-{i}", levels, False)
        wings.append(wing)
        edge(part.right, depth, wings[0])
        edge(part.right, depth + part.depth, wing)
        edge(part.left, depth + part.depth, wing)
        edge(part.left, depth, wing)
    edge(-7, depth, wings[0])
    edge(-7, 0, wings[0])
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
    wings, walls = _outline(recipe, 9 + round(2 * _draw(rng), 3))
    return PlanIR(
        plan_id=f"cottage-{recipe.template}",
        input_format=InputFormat.METRIC_JSON,
        mode=PlanMode.WITH_OPENINGS,
        contour_shape=_LAYOUTS[recipe.template][0],
        scale_origin=ScaleOrigin.METRIC_NATIVE,
        building_kind=BuildingKind.COTTAGE,
        wings=wings,
        walls=walls,
        openings=_openings(recipe.full_storeys),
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

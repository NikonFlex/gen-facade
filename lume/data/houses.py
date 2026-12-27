"""Детерминированный синтез связанного дома и двора."""

from collections.abc import Callable
from hashlib import sha256

import shapely
from pydantic import BaseModel

from lume.contracts import (
    DoorKind,
    HouseSpec,
    RayTable,
    Rng,
    RoofKind,
    RoofStackKind,
    RoofStackRecord,
    RoomGraph,
    YardLayout,
)
from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.style_palettes import get_style_rule
from lume.data.cottages import _selection, cottage_plan
from lume.data.records import Recipe
from lume.data.rooms import doors, fenestration, room_graph
from lume.data.synth import SyntheticCase, certify_plan
from lume.data.yards import YardOptions, synthesize_yard
from lume.geometry.envelope import SurfaceKind, _project


class RichHouseOptions(YardOptions):
    recipe: Recipe = Recipe()


DEFAULT_RICH_OPTIONS = RichHouseOptions()


class RichSyntheticCase(BaseModel):
    model_config = FROZEN_CONFIG
    case: SyntheticCase
    rooms: RoomGraph
    yard: YardLayout
    roof_stacks: tuple[RoofStackRecord, ...]
    stack_bases: dict[str, tuple[float, float, float]]
    door_kinds: dict[str, DoorKind]


def _base(case: SyntheticCase, x: float, y: float) -> tuple[float, float, float]:
    faces = (s.vertices_mm for s in case.shell.surfaces if s.kind is SurfaceKind.ROOF)
    a, b = round(x * 1000), round(y * 1000)
    face = next(f for f in faces if shapely.intersects_xy(shapely.Polygon(f), a, b))
    return a / 1000, b / 1000, _project(face, a, b)[2] / 1000


def _stacks(
    case: SyntheticCase,
) -> tuple[tuple[RoofStackRecord, ...], dict[str, tuple[float, float, float]]]:
    plan = case.inputs.plan
    depth = plan.walls[1].end.y
    roof = case.shell.roofs[0]
    rise = roof.rise_mm / 1000
    peak = plan.wings[0].eave_height_m + rise
    shed = roof.kind is RoofKind.SHED
    y = depth * 0.75 if shed else depth / 2
    bases = {}
    records = []
    for kind, x in [(RoofStackKind.CHIMNEY, -1.0), (RoofStackKind.VENT_SHAFT, 1.0)]:
        bases[kind.value] = _base(case, x, y)
        z = bases[kind.value][2]
        records.append(
            RoofStackRecord(
                stack_id=kind.value,
                kind=kind,
                height_above_roof_m=2 if roof.kind is RoofKind.FLAT else peak - z + 0.6,
            )
        )
    return tuple(records), bases


def _spec(seed: int, recipe: Recipe) -> HouseSpec:
    rule = get_style_rule(recipe.style_profile_id)
    return HouseSpec(
        house_id=f"rich-{seed}-{recipe.template}",
        full_storeys=recipe.full_storeys,
        has_attic=recipe.has_attic,
        style_profile_id=rule.profile_id,
        palette=rule.palette,
        texture=rule.texture,
        photo_reference_sha256=sha256(b"").hexdigest(),
        selected_catalog_item_ids=_selection(rule.profile_id),
        user_overrides=(),
    )


def synthesize_rich_house(
    seed: int,
    rng: Rng,
    total_flux_ulx: Callable[[RayTable], int],
    options: RichHouseOptions = DEFAULT_RICH_OPTIONS,
) -> RichSyntheticCase:
    recipe = options.recipe
    rule = get_style_rule(recipe.style_profile_id)
    spec = _spec(seed, recipe)
    base = fenestration(cottage_plan(recipe, rng), recipe, rule)
    yard = synthesize_yard(
        seed,
        rng,
        base,
        spec,
        parcel_shape=options.parcel_shape,
        terrain_mode=options.terrain_mode,
        priority=options.priority,
    )
    plan, kinds = doors(base, yard, rule, seed)
    case = certify_plan(seed, (plan, yard.site, spec), recipe, total_flux_ulx)
    stacks, bases = _stacks(case)
    return RichSyntheticCase(
        case=case,
        rooms=room_graph(plan, recipe),
        yard=yard,
        roof_stacks=stacks,
        stack_bases=bases,
        door_kinds=kinds,
    )

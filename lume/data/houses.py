"""Детерминированный синтез связанного дома и двора."""

from collections.abc import Callable
from hashlib import sha256

import shapely
from pydantic import BaseModel, model_validator

from lume.contracts import (
    DoorKind,
    HouseSpec,
    PlanIR,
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
from lume.data.compact import CompactSize, compact_windows
from lume.data.cottages import Dimensions, _draw, _selection, plan_for_size, studio_dimensions
from lume.data.records import Recipe, Template
from lume.data.rooms import ATTIC_WINDOW_ROOFS, doors, fenestration, terrace_contact
from lume.data.synth import SyntheticCase, certify_plan
from lume.data.yards import YardOptions, synthesize_yard, vehicle_access
from lume.geometry.envelope import SurfaceKind, _project


class RichHouseOptions(YardOptions):
    recipe: Recipe = Recipe()
    compact: CompactSize | None = None

    @model_validator(mode="after")
    def _check_compact(self):
        if self.compact is None:
            return self
        if self.recipe.template is not Template.RECTANGLE:
            raise ValueError("Компактный план требует прямоугольного контура")
        if self.compact.paired_bedrooms and (
            self.recipe.full_storeys != 2 or min(self.compact.width_m, self.compact.depth_m) < 6
        ):
            raise ValueError("Для двух спален на втором этаже требуется дом от 6 × 6 м")
        if self.recipe.has_attic and (
            self.recipe.roof not in ATTIC_WINDOW_ROOFS
            or self.compact.depth_m > self.compact.width_m
        ):
            raise ValueError("Для мансарды компактного дома нужны боковые фронтоны")
        return self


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
    half = plan.walls[0].end.x
    bases = {}
    records = []
    # Дымоход ближе к коньку, вытяжка кухни на скате её половины дома.
    for kind, x, y in (
        (RoofStackKind.CHIMNEY, -half * 0.32, depth * (0.85 if shed else 0.5)),
        (RoofStackKind.VENT_SHAFT, half * 0.48, depth * (0.62 if shed else 0.39)),
    ):
        bases[kind.value] = _base(case, x, y)
        z = bases[kind.value][2]
        height = 2 if roof.kind is RoofKind.FLAT else peak - z + 0.6
        records.append(
            RoofStackRecord(
                stack_id=kind.value,
                kind=kind,
                height_above_roof_m=height if kind is RoofStackKind.CHIMNEY else 0.55,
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


def house_layout(
    seed: int, rng: Rng, options: RichHouseOptions = DEFAULT_RICH_OPTIONS
) -> tuple[PlanIR, HouseSpec, RoomGraph, YardLayout, dict[str, DoorKind]]:
    recipe = options.recipe
    rule = get_style_rule(recipe.style_profile_id)
    spec = _spec(seed, recipe)
    garage = options.compact is None and seed % 4 == 0
    if options.compact is None:
        size = studio_dimensions(recipe, rng, garage)
        base, rooms = fenestration(plan_for_size(recipe, size), recipe, rule, _draw(rng), garage)
    else:
        size = Dimensions(options.compact.width_m, options.compact.depth_m, 3)
        base, rooms = compact_windows(
            plan_for_size(recipe, size), recipe, options.compact, _draw(rng)
        )
    yard = synthesize_yard(
        seed,
        rng,
        base,
        spec,
        parcel_shape=options.parcel_shape,
        terrain_mode=options.terrain_mode,
        priority=options.priority,
        vehicle_access=vehicle_access(seed, garage),
    )
    plan, kinds = doors(base, yard, rule, garage, service=options.compact is None and seed % 3 == 0)
    return plan, spec, terrace_contact(rooms, plan, kinds), yard, kinds


def synthesize_house_plan(
    seed: int, rng: Rng, options: RichHouseOptions = DEFAULT_RICH_OPTIONS
) -> PlanIR:
    """Все фиксированные проёмы с учётом двора, до проверки света и сборки листа."""
    return house_layout(seed, rng, options)[0]


def synthesize_rich_house(
    seed: int,
    rng: Rng,
    total_flux_ulx: Callable[[RayTable], int],
    options: RichHouseOptions = DEFAULT_RICH_OPTIONS,
) -> RichSyntheticCase:
    plan, spec, rooms, yard, kinds = house_layout(seed, rng, options)
    recipe = options.recipe
    case = certify_plan(seed, (plan, yard.site, spec), recipe, total_flux_ulx)
    stacks, bases = _stacks(case)
    return RichSyntheticCase(
        case=case,
        rooms=rooms,
        yard=yard,
        roof_stacks=stacks,
        stack_bases=bases,
        door_kinds=kinds,
    )

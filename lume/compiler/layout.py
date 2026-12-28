"""Локальная система стены и учёт принятых деталей."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from hashlib import sha256

import shapely

from lume import contracts
from lume.compiler.bindings import CompileContext
from lume.contracts import StyleEvidence, WallZoneRole
from lume.contracts.style_registry import (
    RecipeOrigin,
    SlotGeometryProbe,
    evaluate_capacity_predicate,
    load_style_registry,
    resolve_profile_recipe,
)
from lume.geometry.terrain import WallAxis
from lume.geometry.window_heads import gable_polygon


@dataclass(frozen=True, slots=True)
class SheetOptions:
    roof_stacks: tuple[contracts.RoofStackRecord, ...] = ()
    biome: contracts.PresentationBiome = contracts.PresentationBiome.TEMPERATE_MEADOW
    door_kinds: Mapping[str, contracts.DoorKind] = field(default_factory=dict)
    stack_bases: Mapping[str, tuple[float, float, float]] = field(default_factory=dict)
    entry_equipment: bool = False
    house_number: int | None = None


_registry = cache(load_style_registry)


@dataclass
class Recipe:
    spec: contracts.HouseSpec
    options: SheetOptions
    rule: contracts.StyleArchitecturalRule = field(init=False)
    evidence: dict[int, StyleEvidence] = field(default_factory=dict)
    used: set[int] = field(default_factory=set)
    removed: list[contracts.RemovedDecorRecord] = field(default_factory=list)

    def __post_init__(self):
        profile = self.spec.style_profile_id
        self.rule = contracts.get_style_rule(profile)
        overrides = {
            int(o.value_text) for o in self.spec.user_overrides if o.field_name == "catalog_item_id"
        }
        for entry in resolve_profile_recipe(_registry(), profile):
            n = entry.item_id
            if n not in self.spec.selected_catalog_item_ids:
                continue
            if n in overrides:
                self.evidence[n] = StyleEvidence.USER_OVERRIDE
                continue
            if entry.origin is RecipeOrigin.ATTESTED_SOURCE:
                self.evidence[n] = StyleEvidence.ATTESTED
            elif entry.enabled:
                self.evidence[n] = StyleEvidence.INFERRED

    def variant(self, part: str, count: int) -> int:
        """Один выбор на дом, независимо от порядка стен и семян остальных процедур."""
        key = f"{part}:{self.spec.house_id}".encode()
        return int.from_bytes(sha256(key).digest(), "big") % count

    def drain_color(self):
        # None оставляет нейтральное покрытие металла.
        choices = self.rule.roof_color, self.rule.frame_color, self.spec.palette.primary_color, None
        return choices[self.variant("drain", len(choices))]

    def items(self):
        return tuple(
            contracts.SheetItemRecord(
                item_id=f"catalog:{n}",
                style_evidence=self.evidence[n],
                label=_registry().items[n - 1].name,
            )
            for n in sorted(self.used)
        )


def polygon_points(poly):
    return tuple(contracts.Point2D(x=x, y=y) for x, y in poly.exterior.coords[:-1])


def opening_box(op):
    return shapely.box(op.offset_m, op.sill_m, op.offset_m + op.width_m, op.sill_m + op.height_m)


@dataclass
class Wall:
    recipe: Recipe
    ctx: CompileContext
    axis: WallAxis
    openings: tuple[contracts.PlanOpening, ...]
    zones: list[contracts.WallFinishZone] = field(default_factory=list)
    decor: list[contracts.DecorPlacement] = field(default_factory=list)
    volumes: list[contracts.AttachedVolume] = field(default_factory=list)
    details: list[contracts.OpeningDetail] = field(default_factory=list)

    def __post_init__(self):
        self.id = self.axis.wall.wall_id
        self.width = self.axis.length
        self.rule = self.recipe.rule
        self.ids = dict(self.recipe.evidence)
        self.wing = next(w for w in self.ctx.plan.wings if w.wing_id == self.axis.wall.wing_id)
        self.height = self.wing.eave_height_m
        self.pitch = self.height / self.wing.full_storeys
        scene = self.ctx.scene
        self.roof = next(r for r in scene.roofs if r.wing_id == self.wing.wing_id)
        self.profile = next(p for p in scene.profiles if p.wall_id == self.id)
        self.zero = scene.scene.z_floor0_abs_m
        self.clearance = self.zero - next(
            t.z_terrain_m for t in scene.scene.wall_terrains if t.wall_id == self.id
        )
        self.gable = gable_polygon(self.axis, scene)
        self.body = shapely.box(0, 0, self.width, self.height)
        self.holes = shapely.union_all([opening_box(o) for o in self.openings])
        self.occupied = self.holes
        self.main = next((o for o in self.openings if o.is_main_entrance), None)

    def choose(self, *ids: int) -> int | None:
        available = [n for n in ids if n in self.ids]
        return min(
            available,
            key=lambda n: self.ids[n] is not StyleEvidence.USER_OVERRIDE,
            default=None,
        )

    def allow(self, n, target, probe):
        pred = _registry().items[n - 1].geometry_predicate_id
        ok, why = evaluate_capacity_predicate(pred, probe)
        if not ok and n in self.ids:
            self.reject(n, target, why)
        return ok

    def reject(self, n, target, why):
        pred = _registry().items[n - 1].geometry_predicate_id
        self.recipe.removed.append(
            contracts.RemovedDecorRecord(
                catalog_item_id=n,
                wall_id=self.id,
                target_id=target,
                predicate_id=pred.value,
                reason=why,
            )
        )

    def structural(self, n):
        if self.ids and n not in self.ids and n not in self.ctx.spec.selected_catalog_item_ids:
            self.ids[n] = StyleEvidence.INFERRED
            self.recipe.evidence[n] = StyleEvidence.INFERRED

    def zone(self, role, poly, finish):
        tex = self.ctx.spec.texture
        self.zones.append(
            contracts.WallFinishZone(
                zone_id=f"{self.id}:{role}",
                wall_id=self.id,
                role=role,
                polygon_m=polygon_points(poly),
                material=finish[0],
                color=finish[1],
                pitch_m=tex.pitch_m,
                orientation=tex.orientation,
                corner_phase_m=tex.corner_phase_m,
            )
        )


def _gable_finish(recipe, wall):
    palette = recipe.spec.palette
    variant = recipe.variant("gable", 5)
    # У фахверка фон под балками остаётся общим для всей стены.
    if recipe.rule.profile_id == 9 or variant >= 2:
        return wall
    if variant == 0:
        return palette.accent_material, palette.accent_color
    options = (palette.secondary_material, palette.primary_material, palette.accent_material)
    material = next((m for m in options if m != wall[0]), wall[0])
    return material, wall[1]


def finish(w):
    palette = w.ctx.spec.palette
    primary = (palette.primary_material, palette.primary_color)
    secondary = (palette.secondary_material, palette.secondary_color)
    nodes = [(s, z - w.zero) for s, z in w.profile.knots]
    base = shapely.Polygon([*nodes, (w.width, 0), (0, 0)])
    w.zone(WallZoneRole.PLINTH, base, (w.rule.plinth_material, w.rule.plinth_color))
    w.zone(WallZoneRole.GROUND_STOREY, shapely.box(0, 0, w.width, w.pitch), primary)
    upper = primary
    if w.wing.full_storeys == 2:
        upper = secondary if w.rule.upper_storey_distinct_material else primary
        w.zone(WallZoneRole.UPPER_STOREY, shapely.box(0, w.pitch, w.width, w.height), upper)
    if w.gable.area > 0:
        w.zone(WallZoneRole.GABLE_FIELD, w.gable, _gable_finish(w.recipe, upper))
    if w.main and w.rule.profile_id in (1, 2, 3, 4, 5, 12):
        a = w.main.offset_m
        end = a + w.main.width_m
        # Сохраняем фон до угла хотя бы на половине узкого простенка.
        margin = min(0.4, a / 2, (w.width - end) / 2)
        if margin <= 1e-8:
            return
        stripe = shapely.box(a - margin, 0, end + margin, w.pitch)
        w.zone(WallZoneRole.ACCENT_BAND, stripe, (palette.accent_material, palette.accent_color))


def wall_capacity(w):
    spans = {125: 1.4, 126: 1.4, 132: 0.92, 136: 1.1, 106: 4.5}
    for n in w.ctx.spec.selected_catalog_item_ids:
        probe = SlotGeometryProbe(
            left_pier_m=w.width / 2,
            right_pier_m=w.width / 2,
            required_shutter_m=0.36 if n == 8 else 0.1,
            head_clearance_m=w.height,
            required_head_m=0.12,
            sill_height_m=w.clearance,
            required_sill_m=0.1,
            span_width_m=w.width,
            required_span_m=spans[n] if n in spans else 0.2,
        )
        if not w.allow(n, w.id, probe) and n in w.ids:
            del w.ids[n]

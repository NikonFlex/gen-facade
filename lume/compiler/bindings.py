"""Метрические входы и проверка взаимно однозначных связей до построения ДП."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import hypot, isclose

from lume import contracts, geometry
from lume.metrics_core import RoomTarget, slot_flux_ulx

PLAN_EPS_M = 1e-8


@dataclass(frozen=True, slots=True)
class CompileContext:
    plan: contracts.PlanIR
    scene: geometry.SceneBuild
    lattice: geometry.LatticeBuild
    rays: contracts.RayTable
    rooms: contracts.RoomGraph
    spec: contracts.HouseSpec
    provenance: contracts.SiteProvenance
    min_flux_ulx: Mapping[str, int]
    observers: Mapping[str, frozenset[str]]
    views: Mapping[str, frozenset[str]]


@dataclass(frozen=True, slots=True)
class Slot:
    frame: geometry.SlotFrame
    pool: tuple[contracts.OpeningCandidate, ...]
    fixed: contracts.PlanOpening | None
    blocked: tuple[bool, ...]
    allowed: tuple[bool, ...]

    def rise(self, index: int) -> float:
        """Сдвиг верха относительно горизонта своего этажа без шума вычитания float."""
        return round(self.frame.sill_m + self.pool[index].height_m - self.frame.head_m, 12)


def wall_lengths(plan: contracts.PlanIR) -> dict[str, float]:
    return {w.wall_id: hypot(w.end.x - w.start.x, w.end.y - w.start.y) for w in plan.walls}


def _validate_scene(ctx: CompileContext) -> None:
    plan, scene = ctx.plan, ctx.scene.scene
    walls = {w.wall_id: w.wing_id for w in plan.walls}
    wings = {w.wing_id: w for w in plan.wings}
    roofs = {r.wing_id: r for r in ctx.scene.roofs}
    if (
        len(walls) != len(plan.walls)
        or set(walls) != {w.wall_id for w in scene.wall_terrains}
        or set(walls) != {r.wall_id for r in ctx.lattice.rhythms}
        or {r.wall_id for r in ctx.lattice.rhythms if r.axes_m}
        != {f.wall_id for f in ctx.lattice.slot_frames}
        or set(walls.values()) != wings.keys()
        or wings.keys() != roofs.keys()
        or ctx.spec.full_storeys != max(w.full_storeys for w in plan.wings)
        or ctx.spec.has_attic != any(w.has_attic for w in plan.wings)
        or scene.ifc_transform.matrix[2][3] != scene.z_floor0_abs_m
        or scene.genplan3d_transform.matrix[2][3] != 0
    ):
        raise ValueError("Разрыв связи плана, оболочки, параметров дома или нуля пола")
    for f in ctx.lattice.slot_frames:
        if (
            f.wall_id not in walls
            or walls[f.wall_id] != f.wing_id
            or not 1 <= f.storey <= wings[f.wing_id].full_storeys + roofs[f.wing_id].has_attic
        ):
            raise ValueError(f"Кадр вне стены или этажа {f.slot_id}")


def _validate_ids(ctx: CompileContext) -> None:
    slots = [s.slot_id for s in ctx.lattice.lattice.slots]
    frames = ctx.lattice.slot_frames
    names = [
        *(w.wing_id for w in ctx.plan.wings),
        *(r.wall_id for r in ctx.lattice.rhythms),
        *slots,
    ]
    if (
        not slots
        or len(set(names)) != len(names)
        or slots != [f.slot_id for f in frames]
        or len({f.opening_id for f in frames}) != len(frames)
        or set(slots) != slot_flux_ulx(ctx.rays).keys()
        or set(slots) != ctx.observers.keys()
        or set(slots) != ctx.views.keys()
    ):
        raise ValueError("Некорректное разбиение переменных или привязка физических входов")


def _same(source: contracts.PlanOpening, actual: contracts.PlanOpening) -> bool:
    return (
        source.wall_id == actual.wall_id
        and source.is_main_entrance == actual.is_main_entrance
        and all(
            isclose(a, b, rel_tol=0, abs_tol=PLAN_EPS_M)
            for a, b in (
                (source.offset_m, actual.offset_m),
                (source.width_m, actual.width_m),
                (source.sill_m, actual.sill_m),
                (source.height_m, actual.height_m),
            )
        )
    )


def _fixed(ctx: CompileContext) -> dict[str, contracts.PlanOpening]:
    links = ctx.lattice.fixed_openings
    decoded = geometry.decode_openings(ctx.lattice, links)
    sources = {o.opening_id: o for o in ctx.plan.openings}
    if (
        len(sources) != len(ctx.plan.openings)
        or len(decoded) != len(sources)
        or any(o.opening_id not in sources or not _same(sources[o.opening_id], o) for o in decoded)
        or (
            ctx.plan.mode is contracts.PlanMode.BLANK_CUBE
            and any(not o.is_main_entrance for o in decoded)
        )
    ):
        raise ValueError("Потерян, продублирован или сдвинут проём плана")
    return {link.slot_id: sources[o.opening_id] for link, o in zip(links, decoded, strict=True)}


def _pool(
    slot: contracts.CandidateSlot, links: dict[str, str]
) -> tuple[contracts.OpeningCandidate, ...]:
    items = {c.candidate_id: c for c in slot.candidates}
    if not items or len(items) != len(slot.candidates):
        raise ValueError(f"Пустой или неоднозначный домен {slot.slot_id}")
    if slot.slot_id in links:
        return (items[links[slot.slot_id]],)
    return slot.candidates


def _blocked(plan: contracts.PlanIR, frame: geometry.SlotFrame, width: float) -> bool:
    return frame.storey == 1 and any(
        zone.wall_id == frame.wall_id
        and frame.center_m + width / 2 > zone.start_m
        and frame.center_m - width / 2 < zone.end_m
        for zone in plan.forbidden_zones_floor1
    )


def bind_slots(ctx: CompileContext) -> dict[str, Slot]:
    _validate_scene(ctx)
    _validate_ids(ctx)
    fixed = _fixed(ctx)
    links = {p.slot_id: p.candidate_id for p in ctx.lattice.fixed_openings}
    lengths = wall_lengths(ctx.plan)
    levels = {w.wing_id: w for w in ctx.plan.wings}
    roofs = {r.wing_id: r for r in ctx.scene.roofs}
    result = {}
    for slot, f in zip(ctx.lattice.lattice.slots, ctx.lattice.slot_frames, strict=True):
        pool = _pool(slot, links)
        source = fixed[f.slot_id] if f.slot_id in fixed else None
        wing = levels[f.wing_id]
        top = wing.eave_height_m * f.storey / wing.full_storeys
        if f.storey > wing.full_storeys:
            top = wing.eave_height_m + roofs[f.wing_id].rise_mm / 1000
        clearance = min(f.center_m, lengths[f.wall_id] - f.center_m)
        blocked = tuple(_blocked(ctx.plan, f, c.width_m) for c in pool)
        allowed = tuple(
            c.width_m / 2 <= clearance + (PLAN_EPS_M if source else 0)
            and f.sill_m + c.height_m <= top + PLAN_EPS_M
            and (source is not None or not blocked[i])
            for i, c in enumerate(pool)
        )
        result[f.slot_id] = Slot(f, pool, source, blocked, allowed)
    return result


def room_targets(ctx: CompileContext) -> tuple[RoomTarget, ...]:
    floors = {w.wing_id: w.full_storeys for w in ctx.plan.wings}
    ids = {room.room_id for room in ctx.rooms.rooms}
    walls = wall_lengths(ctx.plan)
    if (
        ids != ctx.min_flux_ulx.keys()
        or len(ids) != len(ctx.rooms.rooms)
        or any(type(n) is not int or n < 0 for n in ctx.min_flux_ulx.values())
        or any(a not in ids or b not in ids for a, b in ctx.rooms.adjacencies)
    ):
        raise ValueError("Не заданы однозначные комнаты и целочисленные пороги")
    targets = []
    for room in ctx.rooms.rooms:
        members = tuple(
            f.slot_id
            for f in ctx.lattice.slot_frames
            if f.wall_id in room.wall_ids
            and room.in_attic == (f.storey > floors[f.wing_id])
            and (room.in_attic or f.storey == room.storey_index)
        )
        if not members or not set(room.wall_ids) <= walls.keys():
            raise ValueError(f"Нет привязки комнаты {room.room_id}")
        targets.append(
            RoomTarget(room.room_id, members, ctx.min_flux_ulx[room.room_id], room.privacy_budget)
        )
    return tuple(targets)

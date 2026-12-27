"""Три такта и независимые от логитов границы доли допустимых траекторий."""

import hashlib
import json
from dataclasses import dataclass
from math import inf
from types import MappingProxyType

from lume import contracts, inference
from lume.compiler.bindings import CompileContext, bind_slots, room_targets
from lume.compiler.factors import CompileLimits, Factors, Groups, Slots, factors_for
from lume.compiler.frontier import Guidance, build_dp
from lume.metrics_core import RoomTarget, slot_flux_ulx


@dataclass(frozen=True, slots=True)
class Compilation:
    graph: contracts.ConstraintGraph
    groups: Groups
    domains: dict[str, int]
    problem: inference.TrajectoryProblem
    separators: Groups
    context: CompileContext
    slots: Slots
    targets: tuple[RoomTarget, ...]
    horizons: dict[str, tuple[float, ...]]


def _room_bounds(
    ctx: CompileContext, room: RoomTarget, flux: dict[str, int]
) -> dict[inference.Region, bool]:
    step = ctx.rays.delta_ulx
    values = [flux[k] for k in room.slot_ids]
    low = sum(contracts.inner_bin(v, step) for v in values) * step
    high = sum(contracts.outer_bin(v, step) for v in values) * step
    masks = [ctx.observers[k] for k in room.slot_ids]
    union = len(set().union(*masks))
    budget, minimum = room.privacy_budget, room.min_flux_ulx
    return {
        inference.Region.INNER: low >= minimum and sum(map(len, masks)) <= budget,
        inference.Region.EXACT: sum(values) >= minimum and union <= budget,
        inference.Region.MASK: high >= minimum and union <= budget,
        inference.Region.MAX: high >= minimum and max(map(len, masks)) <= budget,
    }


def _problem(
    ctx: CompileContext, targets: tuple[RoomTarget, ...], factors: Factors, limits: CompileLimits
) -> inference.TrajectoryProblem:
    # Контракт содержит ровно один поток на слот и не содержит пустого действия.
    # Поэтому условие комнаты постоянно на всех путях одной ветви оболочки.
    flux = slot_flux_ulx(ctx.rays)
    checks = {t.room_id: _room_bounds(ctx, t, flux) for t in targets}
    passes = {r: all(v[r] for v in checks.values()) for r in inference.Region}
    table = build_dp(factors, limits)
    guide = Guidance(table, factors.domains, passes[inference.Region.EXACT])
    log_mass = table.log_z
    terms = [inference.MassTerm(region, log_mass) for region, ok in passes.items() if ok][:1]
    cert = inference.certify(terms)
    impossible = {k for k, v in checks.items() if not v[inference.Region.MASK]}
    if log_mass == -inf:
        impossible.add(ctx.lattice.lattice.lattice_hash)
    conflict = inference.Conflict(tuple(sorted(impossible)), impossible.isdisjoint)
    return inference.TrajectoryProblem(
        factors.groups, guide.proposal, guide.log_potential, cert, conflict
    )


def _identity(ctx: CompileContext) -> str:
    inputs = (ctx.plan, ctx.scene.scene, ctx.spec, ctx.rooms, ctx.rays)
    observations = [(s, sorted(ctx.observers[s]), sorted(ctx.views[s])) for s in sorted(ctx.views)]
    key = (
        [x.model_dump(mode="json") for x in inputs],
        ctx.lattice.lattice.lattice_hash,
        observations,
        dict(ctx.min_flux_ulx),
        ctx.provenance,
    )
    return hashlib.sha256(json.dumps(key, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _summary(ctx: CompileContext, factors: Factors) -> contracts.ConstraintGraph:
    return contracts.ConstraintGraph(
        graph_id=_identity(ctx),
        wing_horizons_tact1=factors.groups[0],
        wall_rhythms_tact2=ctx.lattice.rhythms,
        slot_factors_tact3=tuple(
            contracts.SlotFactor(slot_id=k, domain_size=len(s.pool))
            for k, s in factors.slots.items()
        ),
        active_room_count=factors.rooms,
        max_separator_width=factors.width,
    )


def _snapshot(source: CompileContext) -> CompileContext:
    """Изменение входных словарей после ДП не должно менять паспорт или декодирование."""
    return CompileContext(
        source.plan,
        source.scene,
        source.lattice,
        source.rays,
        source.rooms,
        source.spec,
        source.provenance,
        MappingProxyType(dict(source.min_flux_ulx)),
        MappingProxyType({k: frozenset(v) for k, v in source.observers.items()}),
        MappingProxyType({k: frozenset(v) for k, v in source.views.items()}),
    )


_DEFAULT_LIMITS = CompileLimits()


def compile_constraints(
    ctx: CompileContext, limits: CompileLimits = _DEFAULT_LIMITS
) -> Compilation:
    """Нулевой индекс стены задаёт её ритм, второй вариант снимает стилевую связь."""
    ctx = _snapshot(ctx)
    slots = bind_slots(ctx)
    targets = room_targets(ctx)
    factors = factors_for(ctx, slots, targets)
    graph = _summary(ctx, factors)
    problem = _problem(ctx, targets, factors, limits)
    separators = (*factors.boundaries, ())[-len(slots) :]
    return Compilation(
        graph,
        factors.groups,
        factors.domains.copy(),
        problem,
        separators,
        ctx,
        slots,
        targets,
        factors.horizons,
    )

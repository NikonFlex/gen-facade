"""Локальные ограничения и время жизни переменных в порядке обхода решётки."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from math import prod

from lume.compiler.bindings import PLAN_EPS_M, CompileContext, Slot
from lume.contracts import OpeningCandidate, RhythmMode, RoomRole
from lume.metrics_core import RoomTarget

type Slots = dict[str, Slot]
type Groups = tuple[tuple[str, ...], ...]


@dataclass(frozen=True, slots=True)
class CompileLimits:
    max_rooms: int = 16
    max_width: int = 32
    max_bytes: int = 512 * 1024**2


@dataclass(frozen=True, slots=True)
class Pair:
    earlier: str
    distance: float
    mode: RhythmMode

    def accepts(self, a: OpeningCandidate, b: OpeningCandidate, rhythm: int) -> bool:
        if (a.width_m + b.width_m) / 2 > self.distance + PLAN_EPS_M:
            return False
        if rhythm or self.mode is RhythmMode.FREE:
            return True
        match = self.mode is RhythmMode.PERIODIC or (
            a.shape is b.shape and abs(a.height_m - b.height_m) <= PLAN_EPS_M
        )
        return match and abs(a.width_m - b.width_m) <= PLAN_EPS_M


@dataclass(frozen=True, slots=True)
class Factors:
    slots: Slots
    horizons: dict[str, tuple[float, ...]]
    pairs: dict[str, list[Pair]]
    domains: dict[str, int]
    groups: Groups
    boundaries: Groups
    rooms: int
    width: int

    def preflight(self, limits: CompileLimits) -> int:
        """Верхняя оценка до таблиц. У живого крыла один бит достижения минимума."""
        cells = {k: size * (2 if k in self.horizons else 1) for k, size in self.domains.items()}
        # Бюджет на строку, ключ состояния и рёбра с запасом на объекты CPython.
        counts = [prod(cells[k] for k in live) for live in self.boundaries]
        total = sum(
            count * (512 + 64 * len(live) + 192 * self.domains[name])
            for name, live, count in zip(self.domains, self.boundaries, counts, strict=True)
        )
        if (
            self.rooms > limits.max_rooms
            or self.width > limits.max_width
            or total > limits.max_bytes
        ):
            raise MemoryError(f"ДП: комнаты={self.rooms}, ширина={self.width}, байты≤{total}")
        return max(counts)


def _heights(slots: Slots, wing: str) -> tuple[float, ...]:
    values = {
        s.rise(i)
        for s in slots.values()
        if s.frame.wing_id == wing and s.fixed is None
        for i in range(len(s.pool))
    }
    return tuple(sorted(values)) if values else (0.0,)


def _rows(slots: Slots) -> Iterator[list[Slot]]:
    rows = defaultdict(list)
    for slot in slots.values():
        rows[slot.frame.wall_id, slot.frame.storey].append(slot)
    for row in rows.values():
        yield sorted(row, key=lambda s: s.frame.center_m)


def _links(
    row: list[Slot], mode: RhythmMode, roles: dict[str, frozenset[RoomRole]]
) -> Iterator[tuple[Slot, Slot, RhythmMode]]:
    for a, b in pairwise(row):
        reach = max(c.width_m for c in a.pool) + max(c.width_m for c in b.pool)
        if mode is RhythmMode.PERIODIC and roles[a.frame.slot_id] == roles[b.frame.slot_id]:
            yield a, b, mode
        elif reach / 2 > b.frame.center_m - a.frame.center_m:
            yield a, b, RhythmMode.FREE
    if mode is RhythmMode.MIRROR:
        for i in range(len(row) // 2):
            yield row[i], row[-i - 1], mode


def _pairs(
    ctx: CompileContext, slots: Slots, targets: tuple[RoomTarget, ...]
) -> dict[str, list[Pair]]:
    modes = {r.wall_id: r.rhythm_mode for r in ctx.lattice.rhythms}
    index = {name: i for i, name in enumerate(slots)}
    pairs: dict[str, list[Pair]] = {k: [] for k in slots}
    kinds = {r.room_id: r.role for r in ctx.rooms.rooms}
    roles = {k: frozenset(kinds[t.room_id] for t in targets if k in t.slot_ids) for k in slots}
    for row in _rows(slots):
        mode = modes[row[0].frame.wall_id]
        for a, b, rule in _links(row, mode, roles):
            first, last = sorted((a.frame.slot_id, b.frame.slot_id), key=index.__getitem__)
            # Два заданных планом размера выше стилевого требования, но пересечение запрещено.
            relation = RhythmMode.FREE if a.fixed and b.fixed else rule
            pairs[last].append(Pair(first, b.frame.center_m - a.frame.center_m, relation))
    return pairs


def _boundaries(slots: Slots, pairs: dict[str, list[Pair]], domains: dict[str, int]) -> Groups:
    last = {key: i for i, key in enumerate(domains)}
    for i, key in enumerate(domains):
        if key in slots:
            frame = slots[key].frame
            last[frame.wing_id] = last[frame.wall_id] = i
            for pair in pairs[key]:
                last[pair.earlier] = i
    cuts = [()]
    for i, key in enumerate(domains):
        cuts.append(tuple(k for k in (*cuts[-1], key) if last[k] > i))
    return tuple(cuts[:-1])


def _room_peak(slots: Slots, targets: tuple[RoomTarget, ...]) -> int:
    index = {k: i for i, k in enumerate(slots)}
    changes = [0] * (len(slots) + 1)
    for target in targets:
        positions = [index[k] for k in target.slot_ids]
        changes[min(positions)] += 1
        changes[max(positions) + 1] -= 1
    active = peak = 0
    for change in changes:
        active += change
        peak = max(peak, active)
    return peak


def factors_for(ctx: CompileContext, slots: Slots, targets: tuple[RoomTarget, ...]) -> Factors:
    horizons = {wing.wing_id: _heights(slots, wing.wing_id) for wing in ctx.plan.wings}
    rhythms = {
        r.wall_id: 1 + int(r.rhythm_mode is not RhythmMode.FREE) for r in ctx.lattice.rhythms
    }
    groups = (tuple(horizons), tuple(rhythms), tuple(slots))
    domains = (
        {k: len(v) for k, v in horizons.items()}
        | rhythms
        | {k: len(s.pool) for k, s in slots.items()}
    )
    pairs = _pairs(ctx, slots, targets)
    cuts = _boundaries(slots, pairs, domains)
    return Factors(
        slots,
        horizons,
        pairs,
        domains,
        groups,
        cuts,
        _room_peak(slots, targets),
        max(map(len, cuts)),
    )

"""Ошибка в метрах и деформации gf#863 без обрезания по высоте этажа."""

from collections import defaultdict
from dataclasses import dataclass, replace
from enum import StrEnum

from lume.contracts import PlanOpening

AXIS_TOLERANCE_M = 0.15


class _Coordinate(StrEnum):
    VERTICAL = "sill_m"
    HORIZONTAL = "offset_m"


@dataclass(frozen=True, slots=True)
class WindowSample:
    slot_id: str
    opening: PlanOpening
    storey: int
    observers: frozenset[str]
    views: frozenset[str]

    @property
    def center(self) -> float:
        return self.opening.offset_m + self.opening.width_m / 2

    @property
    def row(self) -> tuple[str, int]:
        return self.opening.wall_id, self.storey


type Layout = tuple[WindowSample, ...]


def axis_offsets(samples: Layout) -> dict[str, float]:
    """Для каждого верхнего окна — ближайшая ось нижних ярусов той же стены."""
    result = {}
    for upper in samples:
        offsets = [
            abs(upper.center - lower.center)
            for lower in samples
            if lower.opening.wall_id == upper.opening.wall_id and lower.storey < upper.storey
        ]
        if offsets:
            result[upper.slot_id] = min(offsets)
    return result


def horizon_error(samples: Layout) -> float | None:
    """Максимальный размах подоконников или перемычек в сравнимых рядах."""
    rows: dict[tuple[str, int], list[PlanOpening]] = defaultdict(list)
    for sample in samples:
        rows[sample.row].append(sample.opening)
    errors = []
    for row in rows.values():
        if len(row) >= 2:
            heads = [o.sill_m + o.height_m for o in row]
            sills = [o.sill_m for o in row]
            errors.extend((max(heads) - min(heads), max(sills) - min(sills)))
    return max(errors, default=None)


def _shift(samples: Layout, selected: Layout, field: _Coordinate, amp: float) -> Layout:
    ordered = sorted(selected, key=lambda s: (s.row, s.center, s.slot_id))
    offsets = {s.slot_id: amp * (-1) ** i for i, s in enumerate(ordered)}
    result = []
    for sample in samples:
        if amp and sample.slot_id in offsets:
            opening = sample.opening
            change = {field.value: getattr(opening, field) + offsets[sample.slot_id]}
            sample = replace(sample, opening=opening.model_copy(update=change))
        result.append(sample)
    return tuple(result)


def break_horizon(samples: Layout, row: tuple[str, int], amp: float) -> Layout:
    return _shift(samples, tuple(s for s in samples if s.row == row), _Coordinate.VERTICAL, amp)


def jitter_axes(samples: Layout, amp: float) -> Layout:
    aligned = {key for key, d in axis_offsets(samples).items() if d <= AXIS_TOLERANCE_M}
    return _shift(
        samples, tuple(s for s in samples if s.slot_id in aligned), _Coordinate.HORIZONTAL, amp
    )

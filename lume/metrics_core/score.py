"""Независимая сверка выбранных слотов с бюджетами помещений."""

from dataclasses import dataclass

from lume.contracts import FacadeSheet, RayTable
from lume.metrics_core.layout import Layout, axis_offsets, horizon_error

PERMILLE = 1000
LIGHT_GAIN_ULX = 10_000_000
PRIVACY_GAIN = 10


@dataclass(frozen=True, slots=True)
class RoomTarget:
    room_id: str
    slot_ids: tuple[str, ...]
    min_flux_ulx: int
    privacy_budget: int


@dataclass(frozen=True, slots=True)
class SheetScore:
    full: bool
    flux_ulx: int
    room_flux_ulx: dict[str, int]
    exposure: int
    view_count: int
    axis_error_m: float | None
    horizon_error_m: float | None


def slot_flux_ulx(table: RayTable) -> dict[str, int]:
    """Тень класса 3 вычитается до локального ослабления и деления каждого вклада."""
    flux = {}
    for entry in table.entries:
        net = entry.flux_ulx - entry.class3_shade_ulx
        if entry.slot_id in flux or net < 0:
            raise ValueError(f"Неоднозначный или отрицательный поток слота {entry.slot_id}")
        flux[entry.slot_id] = net * (PERMILLE - entry.local_attenuation_permille) // PERMILLE
    return flux


def total_flux_ulx(table: RayTable) -> int:
    return sum(slot_flux_ulx(table).values())


def physical_reaction(
    light_full: bool, privacy_full: bool, light_gain_ulx: int, privacy_gain: int
) -> bool:
    return (
        light_full
        and privacy_full
        and min(light_gain_ulx, privacy_gain) >= 0
        and (light_gain_ulx >= LIGHT_GAIN_ULX or privacy_gain >= PRIVACY_GAIN)
    )


def _room_totals(
    targets: tuple[RoomTarget, ...], flux: dict[str, int], observers: dict[str, frozenset[str]]
) -> tuple[dict[str, int], bool]:
    totals = {}
    full = True
    for target in targets:
        ids = target.slot_ids
        if (
            target.room_id in totals
            or len(set(ids)) != len(ids)
            or not set(ids) <= observers.keys()
            or type(target.min_flux_ulx) is not int
            or min(target.min_flux_ulx, target.privacy_budget) < 0
        ):
            raise ValueError(f"Некорректная цель комнаты {target.room_id}")
        totals[target.room_id] = value = sum(flux[key] for key in ids)
        exposed = set().union(*(observers[key] for key in ids))
        full &= value >= target.min_flux_ulx and len(exposed) <= target.privacy_budget
    return totals, full


def score_sheet(
    sheet: FacadeSheet, table: RayTable, samples: Layout, targets: tuple[RoomTarget, ...]
) -> SheetScore:
    """full проверяет только свет и бюджет наблюдателей по всем заданным комнатам."""
    flux = slot_flux_ulx(table)
    walls = {w.wall_id for w in sheet.walls_2d}
    observers = {s.slot_id: s.observers for s in samples}
    if (
        len(observers) != len(samples)
        or not observers.keys() <= flux.keys()
        or len({s.opening.opening_id for s in samples}) != len(samples)
        or any(s.opening.wall_id not in walls for s in samples)
    ):
        raise ValueError("Разрыв связи листа, выбранных проёмов и лучей")
    totals, full = _room_totals(targets, flux, observers)
    windows = tuple(s for s in samples if not s.opening.is_main_entrance)
    return SheetScore(
        full,
        sum(flux[key] for key in observers),
        totals,
        len(set().union(*observers.values())),
        len(set().union(*(s.views for s in samples))),
        max(axis_offsets(windows).values(), default=None),
        horizon_error(windows),
    )

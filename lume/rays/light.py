"""Целочисленная фотометрия и Active Height Query для неизменной квадратуры."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from enum import StrEnum, auto
from typing import Annotated, NamedTuple, Self

from pydantic import BaseModel, Field, FiniteFloat, model_validator

from lume.contracts import RayEntry, SiteProvenance, UncertaintyKind, inner_bin, outer_bin
from lume.contracts.base import FROZEN_CONFIG

INT64_MAX = 2**63 - 1
OUTDOOR_ULX = 10_000 * 1_000_000
FULL = 1000
Identifier = Annotated[str, Field(min_length=1)]
Count = Annotated[int, Field(strict=True, gt=0)]
Weight = Annotated[int, Field(strict=True, ge=0)]
Permille = Annotated[Weight, Field(le=FULL)]


class RayClass(StrEnum):
    ALWAYS_OPEN = "always_open"
    ALWAYS_BLOCKED = "always_blocked"
    UNCERTAIN = "uncertain"


class Metric(StrEnum):
    DIFFUSE = "diffuse"
    PRIVACY = "privacy"
    DIRECT_SUN = "direct_sun"


class Limitation(StrEnum):
    PRIVACY = "privacy_requires_exposure_model"
    DIRECT_SUN = "direct_sun_requires_solar_model"
    ASSUMED_FLAT_FREE = "no_city_certificate_without_explicit_site"


class LightStatus(StrEnum):
    PASS = auto()
    FAIL = auto()
    QUERY = auto()
    NOT_APPLICABLE = auto()


class RayModel(BaseModel):
    model_config = FROZEN_CONFIG


class LocalShade(RayModel):
    """Доли перекрытия. Размер каждой планки задан от полного размера по её оси."""

    cols: Count = 1
    rows: Count = 1
    bar_width_permille: Permille = 0
    bar_height_permille: Permille = 0
    shutter_permille: Permille = 0
    lamella_permille: Permille = 0

    @property
    def clear_axes(self) -> tuple[int, int]:
        return (
            FULL - (self.cols - 1) * self.bar_width_permille,
            FULL - (self.rows - 1) * self.bar_height_permille,
        )

    @model_validator(mode="after")
    def check_grid(self) -> Self:
        if min(self.clear_axes) < 0:
            raise ValueError("планки шире проёма")
        return self

    @property
    def transmission(self) -> int:
        x, y = self.clear_axes
        return x * y * (FULL - self.shutter_permille) * (FULL - self.lamella_permille) // FULL**3


class HeightHit(RayModel):
    """Касание верхней кромки уже перекрывает луч. Высоты от основания соседа."""

    neighbor_id: Identifier
    h_min_m: FiniteFloat = Field(ge=0)
    h_max_m: FiniteFloat = Field(ge=0)
    critical_height_m: FiniteFloat = Field(ge=0)

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.h_min_m > self.h_max_m:
            raise ValueError("обратный интервал высоты")
        return self


class RayEvent(RayModel):
    """Один луч до соседей. shade_weight входит в weight и вычитается ровно раз."""

    weight: Weight
    shade_weight: Weight = 0
    hits: tuple[HeightHit, ...] = ()

    @model_validator(mode="after")
    def check_loss(self) -> Self:
        if self.shade_weight > self.weight:
            raise ValueError("тень больше исходного веса")
        return self


class HeightRequest(RayModel):
    slot_id: Identifier
    provenance: SiteProvenance
    total_weight: Count
    delta_ulx: Count
    outdoor_ulx: Count = OUTDOOR_ULX
    local: LocalShade = LocalShade()
    metric: Metric = Metric.DIFFUSE

    def flux(self, weight: int) -> int:
        return self.outdoor_ulx * weight // self.total_weight

    def light(self, net_weight: int) -> int:
        return self.flux(net_weight) * self.local.transmission // FULL


class HeightAssessment(RayModel):
    """Границы после трёх классов. Запись таблицы соответствует h_max всех соседей."""

    status: LightStatus
    limitation: Limitation | None
    city_certificate_allowed: bool
    entry: RayEntry | None = None
    classes: tuple[RayClass, ...] = ()
    e_min_ulx: int | None = None
    e_max_ulx: int | None = None
    inner_bin: int | None = None
    outer_bin: int | None = None
    uncertainty: UncertaintyKind | None = None
    neighbor_id: str | None = None
    critical_height_m: float | None = None


class _Sweep(NamedTuple):
    classes: tuple[RayClass, ...]
    fixed_weight: int
    net_weight: int
    losses: Counter[tuple[str, float]]


def _check_scale(events: Sequence[RayEvent], threshold: int, request: HeightRequest) -> None:
    if type(threshold) is not int or threshold < 0:
        raise ValueError("порог должен быть неотрицательным целым числом микролюксов")
    # Python int позволяет проверить диапазон до сужения, в том числе для произведения.
    total = sum(ray.weight for ray in events)
    if (
        max(threshold, total, request.outdoor_ulx * request.total_weight, request.delta_ulx)
        > INT64_MAX
    ):
        raise OverflowError("превышен диапазон int64 для лучевой таблицы")
    if total > request.total_weight:
        raise ValueError("вес лучей превысил вес квадратуры")


def _sweep(rays: Sequence[RayEvent]) -> _Sweep:
    ranges: dict[str, tuple[float, float]] = {}
    losses: Counter[tuple[str, float]] = Counter()
    classes: list[RayClass] = []
    fixed = net = 0
    for ray in rays:
        for hit in ray.hits:
            span = (hit.h_min_m, hit.h_max_m)
            if ranges.setdefault(hit.neighbor_id, span) != span:
                raise ValueError("разные интервалы одного соседа")
        if any(h.critical_height_m <= h.h_min_m for h in ray.hits):
            classes.append(RayClass.ALWAYS_BLOCKED)
            continue
        crossings = [
            (h.neighbor_id, h.critical_height_m)
            for h in ray.hits
            if h.critical_height_m <= h.h_max_m
        ]
        remaining = ray.weight - ray.shade_weight
        if crossings:
            classes.append(RayClass.UNCERTAIN)
            # Первый блокировщик забирает весь луч. Совпадающие пороги идут одним скачком.
            losses[min(crossings)] += remaining
        else:
            classes.append(RayClass.ALWAYS_OPEN)
            fixed += ray.weight
            net += remaining
    return _Sweep(tuple(classes), fixed, net, losses)


class _Decision(NamedTuple):
    status: LightStatus
    neighbor: str | None = None
    height: float | None = None


def _compare(sweep: _Sweep, threshold: int, request: HeightRequest) -> _Decision:
    # Идём от h_min к h_max по ID. При запросе предыдущие соседи на максимуме,
    # последующие на минимуме. В точке скачка действует новое перекрытие.
    weight = sweep.net_weight + sweep.losses.total()
    if request.light(weight) < threshold:
        return _Decision(LightStatus.FAIL)
    for key in sorted(sweep.losses):
        weight -= sweep.losses[key]
        if request.light(weight) < threshold:
            return _Decision(LightStatus.QUERY, *key)
    return _Decision(LightStatus.PASS)


def _diffuse(sweep: _Sweep, decision: _Decision, request: HeightRequest) -> HeightAssessment:
    base = request.flux(sweep.fixed_weight)
    entry = RayEntry(
        slot_id=request.slot_id,
        flux_ulx=base,
        class3_shade_ulx=base - request.flux(sweep.net_weight),
        local_attenuation_permille=FULL - request.local.transmission,
        critical_neighbor_height_m=decision.height,
    )
    low = request.light(sweep.net_weight)
    high = request.light(sweep.net_weight + sweep.losses.total())
    explicit = request.provenance is SiteProvenance.GEOJSON_EXPLICIT
    query = decision.status is LightStatus.QUERY
    return HeightAssessment(
        entry=entry,
        status=decision.status,
        classes=sweep.classes,
        e_min_ulx=low,
        e_max_ulx=high,
        inner_bin=inner_bin(low, request.delta_ulx),
        outer_bin=outer_bin(high, request.delta_ulx),
        neighbor_id=decision.neighbor,
        critical_height_m=decision.height,
        uncertainty=UncertaintyKind.NEIGHBOR_HEIGHT if query else None,
        limitation=None if explicit else Limitation.ASSUMED_FLAT_FREE,
        city_certificate_allowed=explicit and decision.status is LightStatus.PASS,
    )


def evaluate_neighbor_uncertainty(
    events: Sequence[RayEvent], threshold_ulx: int, request: HeightRequest
) -> HeightAssessment:
    """Проверить порог и получить критический скачок без повторной трассировки."""
    if request.metric is Metric.DIFFUSE:
        _check_scale(events, threshold_ulx, request)
        sweep = _sweep(events)
        return _diffuse(sweep, _compare(sweep, threshold_ulx, request), request)
    limits = {Metric.PRIVACY: Limitation.PRIVACY, Metric.DIRECT_SUN: Limitation.DIRECT_SUN}
    return HeightAssessment(
        status=LightStatus.NOT_APPLICABLE,
        limitation=limits[request.metric],
        city_certificate_allowed=False,
    )

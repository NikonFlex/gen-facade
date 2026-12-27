"""Панели считают исходы прогонов. Надёжность измеряется отдельно по домам."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import exp, expm1, fsum, lgamma, log, log1p
from pathlib import Path

from lume.contracts import (
    MIN_RELIABILITY_HOUSES,
    SCHEMA_VERSION,
    AblationRowId,
    BenchmarkInput,
    BenchmarkPanel,
    FacadeSheet,
    GenerationResult,
    OutcomeClass,
    RayTable,
)

type PanelTable = dict[tuple[BenchmarkPanel, AblationRowId], dict[OutcomeClass, int]]
_ALPHA = 0.05
_LIMIT = 0.01


@dataclass(frozen=True, slots=True)
class Reliability:
    n: int
    failures: int
    upper_95: float

    @property
    def passed(self) -> bool:
        return self.n >= MIN_RELIABILITY_HOUSES and self.upper_95 < _LIMIT


def _binomial_cdf(k: int, n: int, p: float) -> float:
    # В логарифмах не теряем хвост при (1-p)**n ниже машинного диапазона.
    constant = lgamma(n + 1)
    success, failure = log(p), log1p(-p)
    return fsum(
        exp(constant - lgamma(i + 1) - lgamma(n - i + 1) + i * success + (n - i) * failure)
        for i in range(k + 1)
    )


def p_upper_95(k_failures: int, n: int) -> float:
    """Односторонняя граница Клоппера–Пирсона из P_p(X ≤ k) = 0.05."""
    if type(k_failures) is not int or type(n) is not int or n <= 0 or not 0 <= k_failures <= n:
        raise ValueError("Нужны целые 0 ≤ k ≤ n при n > 0")
    if k_failures == n:
        return 1.0
    if not k_failures:
        return -expm1(log(_ALPHA) / n)
    low, high = 0.0, 1.0
    while low < (mid := (low + high) / 2) < high:
        if _binomial_cdf(k_failures, n, mid) > _ALPHA:
            low = mid
        else:
            high = mid
    return high


def reliability(houses: Iterable[tuple[str, bool]]) -> Reliability:
    """Второе поле — отказ по заранее фиксированному критерию протокола."""
    seen: set[str] = set()
    failures = 0
    for house_id, failed in houses:
        if not house_id.strip() or house_id in seen or type(failed) is not bool:
            raise ValueError(f"Повтор дома или неверная запись {house_id!r}")
        seen.add(house_id)
        failures += failed
    return Reliability(len(seen), failures, p_upper_95(failures, len(seen)))


def aggregate_panels(records: Iterable[BenchmarkInput]) -> PanelTable:
    """Не допускаем повтор одного исхода прогона и пустые ячейки panel × row."""
    table = {
        (panel, row): dict.fromkeys(OutcomeClass, 0)
        for panel in BenchmarkPanel
        for row in AblationRowId
    }
    seen = set()
    for entry in records:
        cell = entry.panel, entry.ablation_row_id
        key = cell, entry.run_id, entry.outcome
        if entry.schema_version != SCHEMA_VERSION or not entry.run_id.strip() or key in seen:
            raise ValueError(f"Некорректная запись или повтор {key}")
        seen.add(key)
        table[cell][entry.outcome] += entry.house_count
    missing = [cell for cell, counts in table.items() if not sum(counts.values())]
    if missing:
        raise ValueError(f"Нет домов для строк ablation {missing}")
    return table


def read_panels(path: Path) -> PanelTable:
    """Поток JSONL из валидируемых BenchmarkInput."""
    with path.open(encoding="utf-8") as source:
        return aggregate_panels(BenchmarkInput.model_validate_json(line) for line in source)


def examine_sheet[T](
    result: GenerationResult,
    sheet: FacadeSheet,
    rays: RayTable,
    metric: Callable[[FacadeSheet, RayTable], T],
) -> T:
    """Внешняя оценка только для предъявленного портфеля."""
    if sheet.sheet_id not in result.portfolio_sheet_ids:
        raise ValueError("Лист не входит в портфель прогона")
    return metric(sheet, rays)

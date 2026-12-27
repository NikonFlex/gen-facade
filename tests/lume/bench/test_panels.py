"""Подомовой экзамен не выводится из агрегированных счётчиков панелей."""

import json
from itertools import product
from math import sqrt
from pathlib import Path

import pytest

from lume.contracts import (
    AblationRowId,
    BenchmarkInput,
    BenchmarkPanel,
    FacadeSheet,
    GenerationResult,
    OutcomeClass,
    RayTable,
)


def test_one_sided_exact_limits() -> None:
    from lume.bench.panels import p_upper_95

    assert p_upper_95(0, 298) == pytest.approx(0.010002432437677733, abs=1e-15)
    assert p_upper_95(0, 299) == pytest.approx(0.009969146792899286, abs=1e-15)
    assert p_upper_95(1, 299) > 0.01
    assert p_upper_95(1, 2) == pytest.approx(sqrt(0.95), abs=1e-14)
    assert p_upper_95(7, 7) == 1
    assert p_upper_95(500, 1000) == pytest.approx(0.5264822688, abs=1e-9)
    for k, n in [(0, 0), (-1, 1), (2, 1), (False, 1), (1, 1.5)]:
        with pytest.raises(ValueError):
            p_upper_95(k, n)


def test_reliability_uses_distinct_houses() -> None:
    from lume.bench.panels import reliability

    houses = [(str(i), False) for i in range(299)]
    passed = reliability(houses)
    assert passed.passed and passed.n == 299 and passed.upper_95 < 0.01
    assert not reliability(houses[:-1]).passed
    failed = reliability([*houses, ("another", True)])
    assert failed.failures == 1 and not failed.passed
    for extra in [("0", False), (" ", True), ("unknown", 0)]:
        with pytest.raises(ValueError):
            reliability([*houses, extra])


def _records() -> list[BenchmarkInput]:
    return [
        BenchmarkInput(
            panel=panel,
            ablation_row_id=row,
            run_id=f"{panel}-{row}-{outcome}",
            outcome=outcome,
            house_count=index + 1,
        )
        for panel, row in product(BenchmarkPanel, AblationRowId)
        for index, outcome in enumerate(OutcomeClass)
    ]


def test_complete_file_and_accumulation(tmp_path: Path) -> None:
    from lume.bench.panels import read_panels

    rows = _records()
    first = rows[0]
    rows.append(first.model_copy(update={"run_id": "extra", "house_count": 8}))
    path = tmp_path / "panel.jsonl"
    path.write_text("\n".join(record.model_dump_json() for record in rows))
    report = read_panels(path)
    assert len(report) == 5 * 13
    assert sum(map(sum, (cell.values() for cell in report.values()))) == 65 * 28 + 8
    for key, counts in report.items():
        assert set(counts) == set(OutcomeClass)
        expected = 9 if key == (first.panel, first.ablation_row_id) else 1
        assert counts[first.outcome] == expected


def test_missing_or_empty_crossing_and_replayed_record() -> None:
    from lume.bench.panels import aggregate_panels

    rows = _records()[::7]
    assert len(rows) == 65
    first = rows[0]
    counts = aggregate_panels(rows)[first.panel, first.ablation_row_id]
    assert len(counts) == 7 and sum(counts.values()) == 1
    for batch in [rows[1:], [*rows, first]]:
        with pytest.raises(ValueError):
            aggregate_panels(batch)
    for change in [{"house_count": 0}, {"schema_version": "old"}, {"run_id": ""}]:
        with pytest.raises(ValueError):
            aggregate_panels([first.model_copy(update=change), *rows[1:]])


def test_external_sheet_metric_checks_portfolio_membership() -> None:
    from lume.bench.panels import examine_sheet

    from lume.metrics_core import total_flux_ulx

    fixtures = Path(__file__).parents[1] / "fixtures" / "contracts"
    bundle = json.loads((fixtures / "valid_bundle.json").read_text())
    result = GenerationResult.model_validate(bundle["GenerationResult"])
    sheet = FacadeSheet.model_validate(bundle["FacadeSheet"])
    table = RayTable.model_validate(bundle["RayTable"])

    def measure(candidate, rays):
        return candidate.sheet_id, total_flux_ulx(rays)

    assert examine_sheet(result, sheet, table, measure) == (sheet.sheet_id, total_flux_ulx(table))
    with pytest.raises(ValueError):
        examine_sheet(result, sheet.model_copy(update={"sheet_id": "other"}), table, measure)

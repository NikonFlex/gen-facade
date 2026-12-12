"""Тесты метрики новизны и проверки на запоминание обучающей выборки (gf#571)."""

from pathlib import Path

import numpy
import pytest

from genfacade import config, pipeline
from genfacade.metrics import novelty
from genfacade.schema import Element, ElementClass, FacadeSheet


def _train_matrix() -> numpy.ndarray:
    rng = numpy.random.default_rng(42)
    return rng.normal(loc=0.0, scale=1.0, size=(40, 6))


def test_exact_copies_have_zero_dist_and_full_copy_rate() -> None:
    train = _train_matrix()
    gen = train[:10].copy()

    report = novelty.evaluate_matrix(gen, train, copy_threshold=0.1)

    assert report is not None
    assert report.mean_nn_dist == pytest.approx(0.0, abs=1e-9)
    assert report.median_nn_dist == pytest.approx(0.0, abs=1e-9)
    assert report.p05_nn_dist == pytest.approx(0.0, abs=1e-9)
    assert report.copy_rate == pytest.approx(1.0)
    assert report.gen_size == 10
    assert report.train_size == 40
    assert report.ref_mean_nn_dist is None
    assert report.nn_ratio is None


def test_distinct_walls_have_positive_dist_and_zero_copy_rate() -> None:
    train = _train_matrix()
    gen = train[:12] + 5.0

    report = novelty.evaluate_matrix(gen, train, copy_threshold=0.1)

    assert report is not None
    assert report.mean_nn_dist > 1.0
    assert report.median_nn_dist > 1.0
    assert report.p05_nn_dist > 0.5
    assert report.copy_rate == pytest.approx(0.0)


def test_nn_ratio_compares_against_reference_walls() -> None:
    train = _train_matrix()
    ref = train[:15] + 4.0
    gen_same_scale = train[15:30] + 4.0
    gen_copied = train[:15].copy()

    rep_new = novelty.evaluate_matrix(gen_same_scale, train, ref=ref, copy_threshold=0.1)
    rep_copy = novelty.evaluate_matrix(gen_copied, train, ref=ref, copy_threshold=0.1)

    assert rep_new is not None and rep_new.ref_mean_nn_dist is not None
    assert rep_new.nn_ratio is not None
    assert rep_new.nn_ratio == pytest.approx(rep_new.mean_nn_dist / rep_new.ref_mean_nn_dist)
    assert 0.5 < rep_new.nn_ratio < 1.5

    assert rep_copy is not None and rep_copy.nn_ratio is not None
    assert rep_copy.nn_ratio == pytest.approx(0.0, abs=1e-9)


def test_empty_input_returns_none() -> None:
    train = _train_matrix()
    empty = numpy.zeros((0, 6))

    assert novelty.evaluate_matrix(empty, train) is None
    assert novelty.evaluate_matrix(train[:5], empty) is None


def _base_sheet(tmp_path: Path) -> FacadeSheet:
    cfg = config.load()
    plan_path = Path("tests/fixtures/simple_house.svg")
    req = pipeline.PlanRun(plan=str(plan_path), text="A simple one-storey house")
    run_dir = pipeline.generate(req, plan_path.read_text(encoding="utf-8"), tmp_path / "run", cfg)
    return pipeline.read_sheet(run_dir)


def _altered_sheet(sheet: FacadeSheet) -> FacadeSheet:
    facades = []
    for f in sheet.facades:
        extra = [
            Element(
                id=f"w{f.side.index}_{i}",
                cls=ElementClass.WINDOW,
                x_m=round(0.6 + i * 1.4, 2),
                y_m=0.9,
                w_m=0.9,
                h_m=1.4,
                floor=0,
            )
            for i in range(3)
            if 0.6 + i * 1.4 + 0.9 < f.side.length_m - 0.3
        ]
        facades.append(f.model_copy(update={"elements": extra}))
    return sheet.model_copy(update={"facades": facades})


def test_sheet_novelty_extracts_wall_features(tmp_path: Path) -> None:
    cfg = config.load()
    sheet = _base_sheet(tmp_path)
    altered = _altered_sheet(sheet)

    same = novelty.evaluate_sheets([sheet], [sheet, altered], cfg.metrics.realism)
    diff = novelty.evaluate_sheets([altered], [sheet], cfg.metrics.realism)

    assert same is not None
    assert same.mean_nn_dist == pytest.approx(0.0, abs=1e-9)
    assert same.copy_rate == pytest.approx(1.0)

    assert diff is not None
    assert diff.mean_nn_dist > 0.0
    assert diff.copy_rate < 1.0


def test_format_report_contains_key_fields() -> None:
    train = _train_matrix()
    report = novelty.evaluate_matrix(train[:8] + 3.0, train, ref=train[8:16] + 3.0)
    assert report is not None

    text = novelty.format_report(report)

    assert "mean_nn_dist" in text
    assert "copy_rate" in text
    assert "nn_ratio" in text

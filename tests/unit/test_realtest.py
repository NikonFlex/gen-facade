"""Таблица против реального теста одной командой (gf#210; `evaluation: Основная таблица на
реальном тесте`): папки строк в обоих режимах, таблица против всех реальных домов и половины
против половины; без обученной модели строки модели нет. Строки моделей при переобучении
(gf#212, tools/retrain.sh): чекпойнт или листы прошлого прогона, чужой словарь — отказ сразу."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from genfacade import pipeline
from genfacade.metrics import calibrate, realtest
from genfacade.models.stub import ModelError
from genfacade.schema import CalibrationRow, Mode, Source

NO_ROWS = realtest.Rows({}, {})
MARKUP = Path(__file__).resolve().parents[2] / "markup"
RUSSIAN = ("st-40496", "st-52299")  # разметки markup/stroim — дома среза


def _rows(out, mode) -> dict:
    return json.loads((out / mode / "rows" / "metrics.json").read_text())["rows"]


def _half(out, mode) -> dict:
    return json.loads((out / mode / "half" / "metrics.json").read_text())["rows"]


@pytest.mark.slow
def test_realtest_builds_rows_and_tables(real, cfg, tmp_path):
    realtest.run(cfg, tmp_path, 0, NO_ROWS)
    for mode in Mode:
        assert sorted(k.rsplit("/", 1)[-1] for k in _rows(tmp_path, mode)) == ["generator",
                                                                               "genplan"]
        half = _half(tmp_path, mode)
        assert [k.rsplit("/", 1)[-1] for k in half] == [*realtest.SUBSTITUTES, "half-a"]
        assert [r["count"] for r in half.values()] == [2] * (len(realtest.SUBSTITUTES) + 1)


@pytest.mark.slow
def test_substitutes_never_meet_their_own_houses(real, cfg, tmp_path):
    """Подмена копирует у дома всё, кроме места окон (gf#268): она — из первой половины домов и
    сравнивается со второй, а не с теми домами, из которых сделана."""
    realtest.run(cfg, tmp_path, 0, NO_ROWS)
    for mode in Mode:
        against = {p.stem for p in (tmp_path / mode / realtest.HALVES[1]).glob("*.json")}
        for name in realtest.SUBSTITUTES:
            own = {p.stem for p in (tmp_path / mode / name).glob("*.json")}
            assert own and not own & against, name


@pytest.mark.slow
def test_summary_has_every_row_of_both_modes(real, cfg, tmp_path):
    realtest.run(cfg, tmp_path, 0, NO_ROWS)
    lines = (tmp_path / realtest.SUMMARY).read_text().splitlines()
    assert lines[0].split(" | ")[3:] == [*cfg.metrics.realtest.summary[:-1],
                                         cfg.metrics.realtest.summary[-1] + " |"]
    body = [line.split(" | ")[:3] for line in lines[2:]]
    names = ["genplan", "generator", *realtest.SUBSTITUTES, "real-half"]
    halves = {*realtest.SUBSTITUTES, "real-half"}
    assert body == [[f"| {n}", m, "2/2" if n in halves else "4/4"]
                    for m in Mode for n in names]


@pytest.mark.slow
def test_sheets_of_earlier_run_become_a_model_row(real, cfg, tmp_path):
    """Модель другой записи токенов ответила своим кодом: её листы — строкой этой таблицы."""
    earlier = tmp_path / "earlier"
    for mode in Mode:
        calibrate.write(earlier / mode / realtest.MODEL, list(real), list(real.values()))
    out = tmp_path / "now"
    realtest.run(cfg, out, 0, realtest.Rows({}, {"old": earlier}))
    for mode in Mode:
        row = _rows(out, mode)[str(out / mode / "model-old")]
        assert (row["count"], row["valid"]) == (4, 1.0)


def test_model_with_other_vocabulary_refused_before_any_work(real, cfg, tmp_path, monkeypatch):
    stale = SimpleNamespace(words=["<answer>", "lost"])
    monkeypatch.setattr(pipeline, "trained_model", lambda settings: stale)
    with pytest.raises(ModelError, match="словарь"):
        realtest.run(cfg, tmp_path / "out", 0, realtest.Rows({"new": tmp_path / "m.pt"}, {}))
    assert not (tmp_path / "out").exists()


def test_missing_sheets_refused_before_any_work(real, cfg, tmp_path):
    with pytest.raises(FileNotFoundError, match="нет листов модели"):
        realtest.run(cfg, tmp_path / "out", 0, realtest.Rows({}, {"old": tmp_path / "none"}))
    assert not (tmp_path / "out").exists()


def test_substitutes_are_calibration_rows():
    """Набор подмен realtest — члены списка строк калибровки, а не его копия строками (C9)."""
    assert all(isinstance(n, CalibrationRow) for n in realtest.SUBSTITUTES)
    assert set(realtest.SUBSTITUTES) <= set(calibrate.ROWS)


@pytest.mark.slow
def test_slice_rows_hold_only_the_houses_of_the_slice(house, cfg, tmp_path, monkeypatch):
    """Срез `russian` (gf#328): строка `genplan@russian` — против эталона только домов из разметки
    папки источника; дом с похожим именем вне папки в срез не входит."""
    marks = tmp_path / "markup"
    (marks / "stroim").mkdir(parents=True)
    for name in RUSSIAN:
        shutil.copy(MARKUP / "stroim" / f"{name}.toml", marks / "stroim")
    paths = cfg.data.manual.paths.model_copy(update={"markup_dir": marks})
    rules = cfg.data.manual.model_copy(update={"paths": paths})
    data = cfg.data.model_copy(update={"manual": rules})
    cfg = cfg.model_copy(update={"data": data})
    houses = {name: house for name in [*RUSSIAN, "st-lookalike", "ffh-1"]}
    monkeypatch.setattr(calibrate, "houses", lambda source, split, count, cfg: houses)
    realtest.run(cfg, tmp_path, 0, NO_ROWS)
    for mode in Mode:
        folder = tmp_path / mode / realtest.SLICES / "russian"
        assert {p.stem for p in (folder / calibrate.REFERENCE).glob("*.json")} == set(RUSSIAN)
        rows = json.loads((folder / "metrics.json").read_text())["rows"]
        assert [r["count"] for r in rows.values()] == [2]
    lines = (tmp_path / realtest.SUMMARY).read_text().splitlines()
    names = [line.split(" | ")[0] for line in lines]
    assert "| genplan@russian" in names


@pytest.mark.slow
def test_fast_mode_skips_control_rows_and_synthetic(house, cfg, tmp_path, monkeypatch):
    """gf#508: `--fast` не читает синтетику и не считает контрольные строки (genplan, generator,
    подмены, real-half) — только строки моделей против эталона."""
    seen_sources = []

    def fake_houses(source, split, count, c):
        seen_sources.append(source)
        return {"h1": house, "h2": house}

    monkeypatch.setattr(calibrate, "houses", fake_houses)
    monkeypatch.setattr(realtest, "_layouts", lambda c, m: {"model": c})
    monkeypatch.setattr(realtest, "answers",
                        lambda given, mode, c, out, model=None: (
                            calibrate.write(out, list(given), list(given.values())) or out))
    realtest.run(cfg, tmp_path, 0, NO_ROWS, fast=True)
    assert seen_sources == [Source.MANUAL]
    text = (tmp_path / realtest.SUMMARY).read_text()
    assert "| model |" in text
    for skipped in ("genplan", "generator", "random", "foreign", "empty", "real-half"):
        assert f"| {skipped} |" not in text


def test_cli_realtest_runs_full_mode_with_folders_and_half(house, cfg, tmp_path, monkeypatch):
    """CLI `realtest` передаёт флаг `fast` в `realtest.run`; без `--fast` строятся контрольные
    папки `_folders` и таблица половин `half` (gf#508)."""
    from genfacade import cli, config
    from genfacade.metrics import table

    table_outs: list[str] = []
    monkeypatch.setattr(config, "load", lambda *paths: cfg)
    monkeypatch.setattr(calibrate, "houses", lambda source, split, count, c: {"h1": house})
    monkeypatch.setattr(realtest, "_layouts", lambda c, m: {})
    monkeypatch.setattr(realtest, "_folders", lambda g, s, m, c, o: ([o / "g"], [o / "sub"]))
    monkeypatch.setattr(table, "run", lambda rs, ref, c, out, *a, **kw: table_outs.append(out.name))
    monkeypatch.setattr(realtest, "_slices", lambda *a, **kw: None)
    monkeypatch.setattr(realtest, "_same_houses", lambda *a, **kw: None)
    monkeypatch.setattr(realtest, "summary", lambda out, c: "| ok |")
    out_dir = tmp_path / "rt"
    out_dir.mkdir()
    args = SimpleNamespace(config=[], out=out_dir, synthetic=0,
                           model=[], sheets=[], vectorized=[], fast=False)
    out = cli.realtest(args)
    assert out == out_dir
    assert table_outs.count("rows") == len(Mode)
    assert table_outs.count("half") == len(Mode)
    assert (out / realtest.SUMMARY).read_text() == "| ok |"

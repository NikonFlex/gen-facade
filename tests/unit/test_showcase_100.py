"""Проверка скрипта генерации демонстрационного набора из 100 домов (gf#774)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from genfacade import config
from genfacade.plan.preprocess import preprocess
from genfacade.schema import Mode, RoofKind
from tools import build_showcase_100
from tools.showcase_plans import PROCEDURAL_PLANS, render_plan_svg


def test_catalog_has_100_unique_diverse_cases() -> None:
    cases = build_showcase_100.SHOWCASE_CASES
    assert len(cases) == 100
    assert len({c.run_id for c in cases}) == 100
    assert len({c.text for c in cases}) == 100
    assert {c.index for c in cases} == set(range(1, 101))

    styles = {c.style for c in cases}
    assert len(styles) == 12

    roofs = {c.roof for c in cases}
    assert roofs == set(RoofKind)

    floors = {c.floors for c in cases}
    assert floors == {1, 2, 3}

    modes = {c.mode for c in cases}
    assert modes == {Mode.WITH_OPENINGS, Mode.BLIND}

    footprints = {c.footprint for c in cases}
    assert len(footprints) == 35
    assert sum(1 for c in cases if c.is_procedural) >= 40
    assert sum(1 for c in cases if not c.is_procedural) >= 40


def test_all_procedural_plans_pass_preprocess() -> None:
    cfg = config.load()
    assert len(PROCEDURAL_PLANS) == 20
    for plan_def in PROCEDURAL_PLANS:
        svg = render_plan_svg(plan_def)
        parsed = preprocess(svg, Mode.WITH_OPENINGS, cfg.plan)
        assert len(parsed.sides) >= 4, plan_def.filename
        assert sum(len(s.openings) for s in parsed.sides) >= 4, plan_def.filename


def test_sharding_partitions_all_100_cases() -> None:
    s0 = build_showcase_100.select_shard(
        build_showcase_100.SHOWCASE_CASES, shard_index=0, shard_count=2
    )
    s1 = build_showcase_100.select_shard(
        build_showcase_100.SHOWCASE_CASES, shard_index=1, shard_count=2
    )
    assert len(s0) == 50
    assert len(s1) == 50
    ids0 = {c.run_id for c in s0}
    ids1 = {c.run_id for c in s1}
    assert ids0.isdisjoint(ids1)
    assert len(ids0 | ids1) == 100


def test_dry_run_prints_100_cases(capsys) -> None:
    rc = build_showcase_100.main(["--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Выбрано кейсов: 100" in out
    assert "уникальных форм=35" in out


def test_require_real_models_rejects_stub() -> None:
    with pytest.raises(RuntimeError, match="Шаг 1 откатился на стаб"):
        build_showcase_100._check_real_models(
            {"step1_model": "stub", "step1_fallback": False, "layout": {"model": "gpt"}}
        )
    with pytest.raises(RuntimeError, match="Шаг 4 откатился на стаб"):
        build_showcase_100._check_real_models(
            {"step1_model": "qlora", "step1_fallback": False, "layout": {"model": "stub"}}
        )


def test_merge_shards_writes_manifest_and_gallery(tmp_path: Path) -> None:
    s0 = tmp_path / "s0"
    s1 = tmp_path / "s1"
    for shard, idx, run_id in ((s0, 1, "sc-001-demo"), (s1, 2, "sc-002-demo")):
        (shard / run_id).mkdir(parents=True)
        (shard / run_id / "06_sheet.svg").write_text("<svg/>", encoding="utf-8")
        (shard / f"shard_{idx - 1}_manifest.json").write_text(
            json.dumps(
                {
                    "count": 1,
                    "houses": [
                        {
                            "index": idx,
                            "run_id": run_id,
                            "actual_style": "classic" if idx == 1 else "modern",
                            "actual_roof": "hip" if idx == 1 else "flat",
                            "actual_floors": 2,
                            "footprint": "z_villa",
                            "mode": "with_openings",
                            "step1_model": "qlora",
                            "step4_model": "model.pt",
                            "errors": 0,
                            "text": f"Дом {idx}",
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    out = tmp_path / "merged"
    summary = build_showcase_100.merge_shards([s0, s1], out)
    assert summary["count"] == 2
    assert summary["clean"] == 2
    assert (out / "manifest.json").is_file()
    assert (out / "index.html").is_file()
    assert (out / "sc-001-demo" / "06_sheet.svg").is_file()
    assert (out / "sc-002-demo" / "06_sheet.svg").is_file()


def test_build_case_reads_real_facade_sheet(tmp_path: Path, monkeypatch) -> None:
    simple = Path(__file__).resolve().parents[1] / "fixtures" / "simple_house.svg"
    monkeypatch.setattr(
        build_showcase_100, "load_plan_svg", lambda _case: simple.read_text(encoding="utf-8")
    )
    cfg = config.load()
    rec = build_showcase_100.build_case(build_showcase_100.SHOWCASE_CASES[0], tmp_path, cfg)
    assert rec["ok"] is True
    assert rec["sides"] == 4
    assert int(rec["openings"]) > 0
    assert int(rec["errors"]) == 0

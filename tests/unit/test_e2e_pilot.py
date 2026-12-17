"""Тесты сквозного мини-эксперимента Шаг 1 → Шаг 6 (`tools/e2e_pilot.py`, gf#732)."""

from __future__ import annotations

import json
from pathlib import Path

from genfacade.schema import Mode
from tools import e2e_pilot


def test_pilot_manifest_has_independent_plans_and_unique_russian_prompts() -> None:
    """В манифесте 15–20 независимых SVG-планов (не из markup/) и уникальные русские тексты."""
    cases = e2e_pilot.load_cases()
    assert 15 <= len(cases) <= 20
    prompts = [case.prompt.strip() for case in cases]
    assert len(set(prompts)) == len(cases)
    for case in cases:
        plan_path = e2e_pilot.REPO_ROOT / case.plan
        assert plan_path.is_file(), f"план не найден: {case.plan}"
        assert "markup/" not in case.plan
        assert any("а" <= ch.lower() <= "я" for ch in case.prompt)


def test_run_pilot_subset_produces_facadebench_and_report(tmp_path: Path) -> None:
    """Прогон независимого плана проходит конвейер и оценивается FacadeBench."""
    cases = e2e_pilot.load_cases()[:1]
    summary = e2e_pilot.run_pilot(cases, out_dir=tmp_path, mode=Mode.WITH_OPENINGS)
    assert summary["total"] == 1
    assert summary["succeeded"] == 1
    assert len(summary["rows"]) == 1
    for row in summary["rows"]:
        assert row["ok"] is True
        assert row["facadebench_status"] in ("PASS", "FAIL")
        assert row["sides_count"] >= 4
        assert row["plan_openings_count"] >= 1
        assert (tmp_path / row["case_id"] / "06_sheet.svg").is_file()
        assert (tmp_path / row["case_id"] / "sheet.json").is_file()

    saved = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert saved["total"] == 1
    md = e2e_pilot.render_markdown(summary)
    assert "FacadeBench" in md
    assert cases[0].case_id in md

"""Unit tests for GF7 fine-shift diagnostic report (h01..h48)."""

import copy
import json
from pathlib import Path

import pytest

from tools.hybrid.gf7 import fine_report, report

FINE_META = {
    3: ("Спальня (лучи): сдвиг +5 см", 0.05),
    4: ("Спальня (лучи): сдвиг −5 см", -0.05),
    5: ("Спальня (лучи): сдвиг +10 см", 0.10),
}


def _opening(u: float, width: float = 1.2) -> dict:
    return {"kind": "window", "u": u, "width": width, "b": 0.9, "t": 2.1}


def _make_base_row(house_id: str, *, fine: bool = False) -> dict:
    base_fixed = [[_opening(2.0)]]
    base_res = {"living": 100.0, "privateRays": 4.0, "garden": 2.0}
    trials = []
    for idx in range(9):
        if idx in FINE_META and fine:
            label, delta = FINE_META[idx]
            fixed = [[_opening(round(2.0 + delta, 6))]]
            res = {"living": 100.0, "privateRays": 2.0 if idx == 4 else 4.0, "garden": 2.0}
            trials.append(
                {
                    "id": idx,
                    "label": label,
                    "ok": True,
                    "result": res,
                    "project": {"input": {"fixed": fixed}},
                }
            )
            continue
        if idx in FINE_META:
            trials.append({"id": idx, "label": f"orig-{idx}", "ok": False, "reason": "отказ"})
            continue
        if idx < 3:
            res = {"living": 120.0, "privateRays": 4.0, "garden": 2.0}
        else:
            res = {"living": 100.0, "privateRays": 4.0, "garden": 3.5}
        trials.append(
            {
                "id": idx,
                "label": f"t{idx}",
                "ok": True,
                "result": res,
                "project": {"input": {"fixed": [[_opening(2.0 + 0.01 * (idx + 1))]]}},
            }
        )
    return {
        "id": house_id,
        "base": {"project": {"input": {"fixed": base_fixed}}, "result": base_res},
        "trials": trials,
    }


def _make_fixture(tmp_path: Path) -> fine_report.FinePaths:
    jobs = []
    gold = {}
    base_houses = []
    jid = 1
    for h_num in range(1, 13):
        hid = f"h{h_num:02d}"
        house_jobs = []
        for goal in report.CORE_GOALS:
            key = f"j{jid:02d}"
            jid += 1
            text = f"Запрос {hid} {goal.value}"
            jobs.append({"id": key, "house": hid, "text": text})
            gold[key] = goal.value
            house_jobs.append(
                {
                    "goal": goal.value,
                    "text": text,
                    "runs": {
                        "blind": {"goal": goal.value},
                        "keyword": {"goal": "light"},
                        "oracle": {"goal": goal.value},
                    },
                }
            )
        base_houses.append({"id": hid, "jobs": house_jobs})

    main_rows = tmp_path / "rows"
    transfer_rows = tmp_path / "transfer" / "rows"
    fine_rows = tmp_path / "fine" / "rows"
    for d in (main_rows, transfer_rows, fine_rows):
        d.mkdir(parents=True)
    for h_num in range(1, 49):
        hid = f"h{h_num:02d}"
        orig = _make_base_row(hid, fine=False)
        fine = _make_base_row(hid, fine=True)
        dest = main_rows if h_num <= 12 else transfer_rows
        (dest / f"{hid}.json").write_text(json.dumps(orig), encoding="utf-8")
        (fine_rows / f"{hid}.json").write_text(json.dumps(fine), encoding="utf-8")

    jobs_path = tmp_path / "jobs.json"
    gold_path = tmp_path / "gold.json"
    base_data_path = tmp_path / "web" / "data.json"
    base_data_path.parent.mkdir(parents=True)
    jobs_path.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    gold_path.write_text(json.dumps(gold), encoding="utf-8")
    base_data_path.write_text(json.dumps({"houses": base_houses}), encoding="utf-8")

    return fine_report.FinePaths(
        jobs=jobs_path,
        gold=gold_path,
        base_data=base_data_path,
        main_rows=main_rows,
        transfer_rows=transfer_rows,
        fine_rows=fine_rows,
        cards=tmp_path / "cards",
        results=tmp_path / "fine" / "results.json",
        data=tmp_path / "web" / "fine" / "data.json",
    )


def test_fine_report_builds_48_houses_with_panel_marker(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path)
    results, data = fine_report.build_fine_report(paths)

    assert results["houses_count"] == 48
    assert results["jobs_count"] == 144
    assert list(results["methods"]) == ["blind", "fixed", "keyword", "oracle"]
    assert results["methods"]["blind"]["label"] == "Qwen · выбор цели"
    assert results["first_three_useful_blind"] == "h01"
    assert results["methods"]["blind"]["houses_three_useful"] == 48
    assert results["all9"]["houses_three_distinct_reachable"] == 48
    assert "+5" in results["summary"] and "−5" in results["summary"] and "+10" in results["summary"]
    assert "48" in results["summary"] and "36" in results["summary"]
    assert "без перепланирования" in results["summary"].lower()

    assert data["panel"] == "fine"
    assert len(data["houses"]) == 48
    assert [j["goal"] for j in data["houses"][0]["jobs"]] == ["light", "privacy", "garden"]
    assert paths.results.is_file() and paths.data.is_file()


def test_fine_report_rejects_mismatched_non_bedroom_trial(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path)
    p = paths.fine_rows / "h01.json"
    row = json.loads(p.read_text(encoding="utf-8"))
    row["trials"][0]["result"]["living"] = 999.0
    p.write_text(json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError, match="trial 0"):
        fine_report.build_fine_report(paths)


def test_fine_report_rejects_wrong_fine_shift_delta(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path)
    p = paths.fine_rows / "h13.json"
    row = json.loads(p.read_text(encoding="utf-8"))
    bad = copy.deepcopy(row)
    bad["trials"][3]["project"]["input"]["fixed"][0][0]["u"] = 2.40
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="delta"):
        fine_report.build_fine_report(paths)

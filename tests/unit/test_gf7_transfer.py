"""Unit tests for GF7 transfer evaluation (h13..h48)."""

import json
from pathlib import Path

import pytest

from tools.hybrid.gf7 import report, transfer


def _make_row(house_id: str, *, privacy_ok: bool = True) -> dict:
    base_res = {"living": 100.0, "privateRays": 4.0, "garden": 2.0}
    trials = []
    for idx in range(9):
        if 3 <= idx < 6 and not privacy_ok:
            trials.append({"id": idx, "label": f"t{idx}", "ok": False, "reason": "отказ"})
            continue
        if idx < 3:
            res = {"living": 130.0 - idx * 5, "privateRays": 4.0, "garden": 2.0}
        elif idx < 6:
            res = {"living": 100.0, "privateRays": 1.0 + (idx - 3), "garden": 2.0}
        else:
            res = {"living": 100.0, "privateRays": 4.0, "garden": 4.0 - (idx - 6) * 0.5}
        trials.append(
            {
                "id": idx,
                "label": f"t{idx}",
                "ok": True,
                "result": res,
                "project": {"input": {"fixed": [[idx]]}},
            }
        )
    return {
        "id": house_id,
        "base": {"project": {"input": {"fixed": [[-1]]}}, "result": base_res},
        "trials": trials,
    }


def _make_fixture(tmp_path: Path, *, privacy_ok_from: int = 15) -> transfer.TransferPaths:
    jobs = []
    gold = {}
    base_houses = []
    jid = 1
    for h_num in range(1, 13):
        hid = f"h{h_num:02d}"
        house_jobs = []
        for goal in (report.Goal.GARDEN, report.Goal.LIGHT, report.Goal.PRIVACY):
            key = f"j{jid:02d}"
            jid += 1
            text = f"Запрос {hid} {goal.value}"
            jobs.append({"id": key, "house": hid, "text": text})
            gold[key] = goal.value
            # Make blind match gold, keyword always guess light.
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

    rows_dir = tmp_path / "transfer" / "rows"
    rows_dir.mkdir(parents=True)
    for h_num in range(13, 49):
        hid = f"h{h_num:02d}"
        row = _make_row(hid, privacy_ok=h_num >= privacy_ok_from)
        (rows_dir / f"{hid}.json").write_text(json.dumps(row), encoding="utf-8")

    jobs_path = tmp_path / "jobs.json"
    gold_path = tmp_path / "gold.json"
    base_data_path = tmp_path / "web" / "data.json"
    base_data_path.parent.mkdir(parents=True)
    jobs_path.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    gold_path.write_text(json.dumps(gold), encoding="utf-8")
    base_data_path.write_text(json.dumps({"houses": base_houses}), encoding="utf-8")

    return transfer.TransferPaths(
        jobs=jobs_path,
        gold=gold_path,
        base_data=base_data_path,
        rows=rows_dir,
        cards=tmp_path / "cards",
        results=tmp_path / "transfer" / "results.json",
        data=tmp_path / "web" / "transfer" / "data.json",
    )


def test_transfer_builds_results_and_ordered_gallery(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path, privacy_ok_from=15)
    results, data = transfer.build_transfer(paths)

    assert results["houses_count"] == 36
    assert results["jobs_count"] == 108
    assert list(results["methods"]) == ["blind", "fixed", "keyword", "oracle"]
    assert results["methods"]["blind"]["label"] == "Qwen · выбор цели"
    assert results["first_three_useful_blind"] == "h15"
    assert results["methods"]["blind"]["houses_three_useful"] == 34
    assert results["methods"]["oracle"]["mean"] == results["methods"]["blind"]["mean"]
    assert results["methods"]["keyword"]["goal_accuracy"] == pytest.approx(1 / 3, abs=1e-4)
    assert results["all9"]["reachable_by_goal"]["privacy"] == 34
    assert results["all9"]["houses_three_reachable"] == 34
    assert results["all9"]["houses_three_distinct_reachable"] == 34
    assert "blind" not in results["summary"].lower()
    assert ";" not in results["summary"]
    assert "выбор цели Qwen без повторного вызова" in results["summary"]

    assert [m["id"] for m in data["methods"]] == ["blind", "fixed", "keyword", "oracle"]
    assert data["methods"][0]["label"] == "Qwen · выбор цели"
    assert len(data["houses"]) == 36
    assert [j["goal"] for j in data["houses"][0]["jobs"]] == ["light", "privacy", "garden"]
    assert set(data["houses"][0]["jobs"][0]["runs"]) == {"blind", "fixed", "keyword", "oracle"}
    assert paths.results.is_file() and paths.data.is_file()


def test_transfer_first_three_useful_is_null_when_none(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path, privacy_ok_from=99)
    results, _ = transfer.build_transfer(paths)
    assert results["first_three_useful_blind"] is None
    assert results["methods"]["blind"]["houses_three_useful"] == 0
    assert results["all9"]["houses_three_reachable"] == 0
    assert results["all9"]["houses_three_distinct_reachable"] == 0


def test_transfer_distinguishes_same_vs_distinct_all9_reachable(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path, privacy_ok_from=99)
    # Give h13 a single trial that improves all 3 goals at once with the SAME geometry.
    row = _make_row("h13", privacy_ok=False)
    row["trials"][0]["result"] = {"living": 130.0, "privateRays": 1.0, "garden": 4.0}
    row["trials"][0]["project"] = {"input": {"fixed": [[99]]}}
    for idx in (1, 2, 6, 7, 8):
        row["trials"][idx] = {"id": idx, "label": f"t{idx}", "ok": False, "reason": "отказ"}
    (paths.rows / "h13.json").write_text(json.dumps(row), encoding="utf-8")

    results, _ = transfer.build_transfer(paths)
    assert results["all9"]["houses_three_reachable"] == 1
    assert results["all9"]["houses_three_distinct_reachable"] == 0


def test_transfer_rejects_text_mismatch(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path)
    base_data = json.loads(paths.base_data.read_text(encoding="utf-8"))
    base_data["houses"][0]["jobs"][0]["text"] = "Подменённый текст"
    paths.base_data.write_text(json.dumps(base_data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="Text mismatch"):
        transfer.build_transfer(paths)


def test_transfer_rejects_missing_source_house(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path)
    base_data = json.loads(paths.base_data.read_text(encoding="utf-8"))
    base_data["houses"].pop()
    paths.base_data.write_text(json.dumps(base_data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="h01"):
        transfer.build_transfer(paths)


def test_transfer_fails_when_row_missing(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path)
    (paths.rows / "h48.json").unlink()
    with pytest.raises(FileNotFoundError, match="h48"):
        transfer.build_transfer(paths)

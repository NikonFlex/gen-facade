"""Unit tests for GF7 report generator (tools.hybrid.gf7.report)."""

import json
from pathlib import Path

import pytest

from tools.hybrid.gf7 import policy, report


def _project(width: float, sill: float = 0.9) -> dict:
    return {
        "version": "2.5",
        "input": {
            "width": 10.0,
            "depth": 8.0,
            "roles": ["street", "side", "garden", "side"],
            "fixed": [[{"u": 3.0, "width": width, "b": sill, "t": 2.3, "kind": "window"}]],
        },
    }


def _result(living: float, rays: int, garden: float) -> dict:
    return {"living": living, "privateRays": rays, "garden": garden}


def _logits_for(cls: int) -> list[float]:
    vec = [0.0] * 10
    vec[cls + 1] = 5.0
    return vec


def _make_dataset(tmp_path: Path, count: int = 12) -> dict[str, Path]:
    rows_dir = tmp_path / "rows"
    choices_dir = tmp_path / "choices"
    cards_dir = tmp_path / "cards"
    rows_dir.mkdir()
    choices_dir.mkdir()
    cards_dir.mkdir()

    jobs = []
    gold = {}
    texts = {
        "light": "Сделайте свет в гостиной намного ярче.",
        "privacy": "Спальню видно с улицы, защитите приватность.",
        "garden": "Хочу панорамное остекление в сад.",
    }
    goal_order = ("light", "privacy", "garden")

    for i in range(1, count + 1):
        hid = f"h{i:02d}"
        base_res = _result(100.0, 10, 2.0)
        trials = []
        for aid in range(9):
            if aid == 3:
                trials.append({"id": aid, "label": f"a{aid}", "ok": False, "reason": "простенок"})
            elif aid in (0, 1, 2):
                gain = 30.0 - aid * 8.0
                trials.append(
                    {
                        "id": aid,
                        "label": f"a{aid}",
                        "ok": True,
                        "result": _result(100.0 + gain, 10, 2.0),
                        "project": _project(1.8 + 0.1 * (3 - aid)),
                    }
                )
            elif aid in (4, 5):
                drop = 3 if aid == 4 else 2
                trials.append(
                    {
                        "id": aid,
                        "label": f"a{aid}",
                        "ok": True,
                        "result": _result(100.0, 10 - drop, 2.0),
                        "project": _project(1.7, 0.9 - 0.05 * aid),
                    }
                )
            else:
                add = 0.8 - (aid - 6) * 0.2
                trials.append(
                    {
                        "id": aid,
                        "label": f"a{aid}",
                        "ok": True,
                        "result": _result(105.0, 10, 2.0 + add),
                        "project": _project(2.0, 0.75 - 0.05 * (aid - 6)),
                    }
                )
        row = {"base": {"project": _project(1.8), "result": base_res}, "trials": trials}
        (rows_dir / f"{hid}.json").write_text(json.dumps(row), encoding="utf-8")

        card_dir = cards_dir / hid
        card_dir.mkdir()
        (card_dir / "card.json").write_text(
            json.dumps({"label": "Минимализм", "scheme": "Тест"}),
            encoding="utf-8",
        )

        for g in goal_order:
            jid = f"{hid}-{g}"
            text = texts[g]
            jobs.append({"id": jid, "house": hid, "text": text})
            gold[jid] = g
            pred_goal = goal_order.index(g)
            # For privacy, make agent switch to garden on second decision
            second = 2 if g == "privacy" else pred_goal
            p1 = policy.first_prompt(text)
            p2 = policy.second_prompt(text, pred_goal, base_res, trials[3 * pred_goal])
            choice = {
                "id": jid,
                "goal": pred_goal,
                "second": second,
                "keyword": policy.keyword(text),
                "prompts": [p1, p2],
                "logits": [_logits_for(pred_goal), _logits_for(second)],
                "seconds": [0.4, 0.5],
            }
            (choices_dir / f"{jid}.json").write_text(json.dumps(choice), encoding="utf-8")

    jobs_path = tmp_path / "jobs.json"
    gold_path = tmp_path / "gold.json"
    jobs_path.write_text(json.dumps(jobs), encoding="utf-8")
    gold_path.write_text(json.dumps(gold), encoding="utf-8")
    return {
        "jobs": jobs_path,
        "gold": gold_path,
        "choices": choices_dir,
        "rows": rows_dir,
        "cards": cards_dir,
        "results": tmp_path / "results.json",
        "data": tmp_path / "web" / "data.json",
    }


def test_score_percent_handles_zero_cap_negative_and_precision():
    base = _result(100.0, 10, 2.0)
    assert report.score_goal(base, _result(250.0, 10, 2.0), report.Goal.LIGHT) == 100.0
    assert report.score_goal(base, _result(80.0, 10, 2.0), report.Goal.LIGHT) == -20.0
    assert report.score_goal(base, _result(100.0, 7, 2.0), report.Goal.PRIVACY) == 30.0
    assert report.score_goal(base, _result(100.0, 12, 2.0), report.Goal.PRIVACY) == -20.0
    assert report.score_goal(base, _result(100.0, 10, 2.5), report.Goal.GARDEN) == 25.0
    # Full precision retained (not rounded to 6 decimals)
    precise = report.score_goal(_result(3.0, 10, 2.0), _result(4.0, 10, 2.0), report.Goal.LIGHT)
    assert precise == (100.0 / 3.0)
    zero_base = _result(0.0, 0, 0.0)
    for g in (report.Goal.LIGHT, report.Goal.PRIVACY, report.Goal.GARDEN):
        assert report.score_goal(zero_base, _result(50.0, 2, 1.0), g) == 0.0


def test_build_report_creates_results_and_gallery_data(tmp_path: Path):
    paths = _make_dataset(tmp_path)
    # Shuffle jobs order to verify web_data keeps stable light/privacy/garden order
    jobs_data = json.loads(paths["jobs"].read_text(encoding="utf-8"))
    jobs_data.reverse()
    paths["jobs"].write_text(json.dumps(jobs_data), encoding="utf-8")

    cfg = report.ReportPaths(
        jobs=paths["jobs"],
        gold=paths["gold"],
        choices=paths["choices"],
        rows=paths["rows"],
        cards=paths["cards"],
        results=paths["results"],
        data=paths["data"],
    )
    results, web = report.build_report(cfg)

    assert paths["results"].is_file()
    assert paths["data"].is_file()
    assert len(web["houses"]) == 12
    for h_obj in web["houses"]:
        assert [j["goal"] for j in h_obj["jobs"]] == ["light", "privacy", "garden"]
    assert results["jobs_count"] == 36
    assert results["methods"]["fixed"]["attempts_template"] == [0, 5, 7]
    assert results["methods"]["agent"]["switches"] == 12
    assert results["paired_ci"]["agent_vs_fixed"]["n_houses"] == 12
    assert results["paired_ci"]["blind_vs_keyword"]["n_houses"] == 12
    for m_key in ("agent", "keyword"):
        sub = results["methods"][m_key]["by_subgroup"]
        assert set(sub.keys()) == {"direct", "indirect", "distract"}
        assert all(sub[g]["count"] == 12 for g in ("direct", "indirect", "distract"))
    assert results["all9"]["mean"] > 0.0
    assert "без ОС" not in results["summary"]

    # Check privacy job: agent switched to garden, step 1 refused (id=3)
    priv_job = next(j for j in web["houses"][0]["jobs"] if j["goal"] == "privacy")
    agent_run = priv_job["runs"]["agent"]
    assert [s["id"] for s in agent_run["steps"]] == [3, 6, 7]
    assert agent_run["steps"][0]["ok"] is False
    assert agent_run["steps"][0]["project"] is None
    assert agent_run["goal"] == "privacy"
    assert agent_run["second"] == "garden"

    # Gallery data contract check: base has project and result, runs have all 5 methods
    for m_id in ("agent", "fixed", "keyword", "blind", "oracle"):
        assert m_id in priv_job["runs"]


def test_validation_catches_prompt_and_logit_mismatch(tmp_path: Path):
    paths = _make_dataset(tmp_path)
    bad_file = paths["choices"] / "h01-light.json"
    bad = json.loads(bad_file.read_text(encoding="utf-8"))
    bad["goal"] = 2  # mismatch with logits[0] -> 0
    bad_file.write_text(json.dumps(bad), encoding="utf-8")

    cfg = report.ReportPaths(
        jobs=paths["jobs"],
        gold=paths["gold"],
        choices=paths["choices"],
        rows=paths["rows"],
        cards=paths["cards"],
        results=paths["results"],
        data=paths["data"],
    )
    with pytest.raises(ValueError, match="goal"):
        report.build_report(cfg)


def test_validation_catches_incomplete_dataset(tmp_path: Path):
    paths = _make_dataset(tmp_path, count=2)
    cfg = report.ReportPaths(
        jobs=paths["jobs"],
        gold=paths["gold"],
        choices=paths["choices"],
        rows=paths["rows"],
        cards=paths["cards"],
        results=paths["results"],
        data=paths["data"],
    )
    with pytest.raises(ValueError, match="36"):
        report.build_report(cfg)

"""Unit tests for GF7 INT8 vs streaming-FP32 comparison and A4 HTML summary."""

import json
from pathlib import Path

import pytest

from tools.hybrid.gf7 import compare, policy, report


def _opening(u: float, width: float = 1.2) -> dict:
    return {"kind": "window", "u": u, "width": width, "b": 0.9, "t": 2.1}


def _logits(cls: int) -> list[float]:
    vals = [-5.0] * 10
    vals[cls + 1] = 5.0
    return vals


def _make_row(hid: str, *, fine: bool = False) -> dict:
    base_fixed = [[_opening(2.0)]]
    base_res = {"living": 100.0, "privateRays": 4.0, "garden": 2.0}
    fine_meta = {
        3: ("Спальня (лучи): сдвиг +5 см", 0.05),
        4: ("Спальня (лучи): сдвиг −5 см", -0.05),
        5: ("Спальня (лучи): сдвиг +10 см", 0.10),
    }
    trials = []
    for idx in range(9):
        if idx in fine_meta and fine:
            label, delta = fine_meta[idx]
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
        if idx in fine_meta:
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
        "id": hid,
        "base": {"project": {"input": {"fixed": base_fixed}}, "result": base_res},
        "trials": trials,
    }


def _make_fixture(tmp_path: Path) -> compare.ComparePaths:
    root = tmp_path / "gf7"
    for rel in (
        "choices",
        "reference/first",
        "reference/choices",
        "rows",
        "transfer/rows",
        "fine/rows",
        "cards",
    ):
        (root / rel).mkdir(parents=True, exist_ok=True)

    jobs = []
    gold = {}
    goal_list = [report.Goal.LIGHT, report.Goal.PRIVACY, report.Goal.GARDEN]
    jid = 1
    for h_num in range(1, 13):
        hid = f"h{h_num:02d}"
        for g in goal_list:
            key = f"j{jid:02d}"
            jid += 1
            text = (
                "Сделайте гостиную светлее."
                if g is report.Goal.LIGHT
                else (
                    "Скройте спальню от взглядов с улицы."
                    if g is report.Goal.PRIVACY
                    else "Хочу панораму гостиной в сад."
                )
            )
            jobs.append({"id": key, "house": hid, "text": text})
            gold[key] = g.value

    for h_num in range(1, 49):
        hid = f"h{h_num:02d}"
        orig = _make_row(hid, fine=False)
        fine = _make_row(hid, fine=True)
        dest = root / "rows" if h_num <= 12 else root / "transfer/rows"
        (dest / f"{hid}.json").write_text(json.dumps(orig), encoding="utf-8")
        (root / "fine/rows" / f"{hid}.json").write_text(json.dumps(fine), encoding="utf-8")

    (root / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    (root / "gold.json").write_text(json.dumps(gold), encoding="utf-8")

    rows_cache = {
        f"h{n:02d}": json.loads((root / "rows" / f"h{n:02d}.json").read_text(encoding="utf-8"))
        for n in range(1, 13)
    }

    for idx, job in enumerate(jobs):
        jid_s = job["id"]
        g_idx = report.INDEX_BY_GOAL[report.Goal(gold[jid_s])]
        row = rows_cache[job["house"]]
        p1 = policy.first_prompt(job["text"])
        kw = policy.keyword(job["text"])

        # INT8 misses first 2 privacy requests; FP32 gets all 36 right.
        int8_g = 0 if (g_idx == 1 and idx < 6) else g_idx
        ref_g = g_idx
        l1_int8 = _logits(int8_g)
        l1_ref = _logits(ref_g)
        l2 = _logits(ref_g)
        p2_int8 = policy.second_prompt(
            job["text"], int8_g, row["base"]["result"], row["trials"][3 * int8_g]
        )
        p2_ref = policy.second_prompt(
            job["text"], ref_g, row["base"]["result"], row["trials"][3 * ref_g]
        )
        (root / "choices" / f"{jid_s}.json").write_text(
            json.dumps(
                {
                    "id": jid_s,
                    "goal": int8_g,
                    "second": ref_g,
                    "keyword": kw,
                    "prompts": [p1, p2_int8],
                    "logits": [l1_int8, l2],
                    "seconds": [1.0, 2.0],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (root / "reference/first" / f"{jid_s}.json").write_text(
            json.dumps(
                {
                    "id": jid_s,
                    "goal": ref_g,
                    "prompt": p1,
                    "logits": l1_ref,
                    "seconds": 10.5,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        # Simulated cache-hit seconds[0]=0.001 must NOT be used in totals.
        (root / "reference/choices" / f"{jid_s}.json").write_text(
            json.dumps(
                {
                    "id": jid_s,
                    "goal": ref_g,
                    "second": ref_g,
                    "keyword": kw,
                    "prompts": [p1, p2_ref],
                    "logits": [l1_ref, l2],
                    "seconds": [0.001, 5.25],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    # Create primary INT8 results via the real report builder.
    int8_paths = report.ReportPaths(
        jobs=root / "jobs.json",
        gold=root / "gold.json",
        choices=root / "choices",
        rows=root / "rows",
        cards=root / "cards",
        results=root / "results.json",
        data=root / "web/data.json",
    )
    report.build_report(int8_paths)
    # Minimal primary fine results for comparison display.
    (root / "fine/results.json").parent.mkdir(parents=True, exist_ok=True)
    (root / "fine/results.json").write_text(
        json.dumps(
            {
                "methods": {"blind": {"houses_three_useful": 0}},
                "all9": {"houses_three_distinct_reachable": 48},
                "first_three_useful_blind": None,
            }
        ),
        encoding="utf-8",
    )

    return compare.ComparePaths(
        jobs=root / "jobs.json",
        gold=root / "gold.json",
        int8_choices=root / "choices",
        int8_results=root / "results.json",
        int8_fine_results=root / "fine/results.json",
        ref_first=root / "reference/first",
        ref_choices=root / "reference/choices",
        ref_timed=root / "reference/timed",
        main_rows=root / "rows",
        transfer_rows=root / "transfer/rows",
        fine_rows=root / "fine/rows",
        cards=root / "cards",
        ref_results=root / "reference/results.json",
        ref_transfer_results=root / "reference/transfer/results.json",
        ref_fine_results=root / "reference/fine/results.json",
        ref_data=root / "web/reference/data.json",
        ref_transfer_data=root / "web/reference/transfer/data.json",
        ref_fine_data=root / "web/reference/fine/data.json",
        comparison_json=root / "comparison.json",
        comparison_html=root / "web/comparison.html",
    )


def test_compare_builds_timed_reports_json_and_a4_html(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path)
    orig_ref_choice = (paths.ref_choices / "j01.json").read_bytes()

    comp = compare.build_comparison(paths)

    # Never mutates original reference/choices.
    assert (paths.ref_choices / "j01.json").read_bytes() == orig_ref_choice
    timed = json.loads((paths.ref_timed / "j01.json").read_text(encoding="utf-8"))
    assert timed["seconds"] == [10.5, 5.25]

    assert comp["recognition"]["fp32_correct"] == 36
    assert comp["recognition"]["int8_correct"] == 34
    assert comp["recognition"]["paired"] == {
        "fp32_only": 2,
        "int8_only": 0,
        "both_ok": 34,
        "both_bad": 0,
    }
    assert comp["timing"]["ref_first_total_s"] == pytest.approx(36 * 10.5)
    assert comp["timing"]["ref_second_total_s"] == pytest.approx(36 * 5.25)
    assert comp["timing"]["ref_total_s"] == pytest.approx(36 * 15.75)

    for out_file in (
        paths.ref_results,
        paths.ref_transfer_results,
        paths.ref_fine_results,
        paths.ref_data,
        paths.ref_transfer_data,
        paths.ref_fine_data,
        paths.comparison_json,
        paths.comparison_html,
    ):
        assert out_file.is_file()

    html = paths.comparison_html.read_text(encoding="utf-8")
    assert "<script" not in html.lower()
    assert "Один дом для трёх заказчиков" in html
    assert "Формат A4, без JS" not in html
    assert "FP32 без сжатия" not in html
    assert "без переплан." not in html
    assert "без INT8" in html and "BF16" in html and "FP32" in html
    assert "1 вызов" in html and "Один вызов − словарь" in html
    assert "2 вызова" in html
    assert "Что дал второй вызов" in html
    assert "включает ноль" in html or "выше нуля" in html or "ниже нуля" in html
    assert "пересекает ноль" not in html
    assert "Вывод по нулю" not in html
    assert "лучей с улицы на" in html and "меньше" in html
    assert "без загрузки" in html
    assert "п.п." in html and "описательные" in html.lower()
    assert "https://nikusya-vps--8867.getbb.app/reference/fine/#h01/privacy/blind/3" in html
    assert "INT8" in html and "48" in html and "36" in html


def test_compare_rejects_mismatched_cached_logits(tmp_path: Path) -> None:
    paths = _make_fixture(tmp_path)
    p = paths.ref_choices / "j01.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    data["logits"][0][1] = -99.0
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="logits"):
        compare.build_comparison(paths)

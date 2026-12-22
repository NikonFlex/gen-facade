"""Перенос первых решений GF7 (blind, fixed, keyword, oracle) на дома h13…h48."""

import argparse
import json
from dataclasses import dataclass
from itertools import product
from pathlib import Path

from tools.hybrid.gf7 import policy, report

SOURCE_HOUSES = frozenset(f"h{i:02d}" for i in range(1, 13))
TRANSFER_START = 13
TRANSFER_END = 48
TRANSFER_HOUSES = TRANSFER_END - TRANSFER_START + 1
TRANSFER_JOBS = TRANSFER_HOUSES * len(report.CORE_GOALS)
TRANSFER_METHODS = (
    report.Method.BLIND,
    report.Method.FIXED,
    report.Method.KEYWORD,
    report.Method.ORACLE,
)
BLIND_LABEL = "Qwen · выбор цели"

DEFAULT_BASE_DATA = Path("outputs/gf7/web/data.json")
DEFAULT_TRANSFER_ROWS = Path("outputs/gf7/transfer/rows")
DEFAULT_TRANSFER_RESULTS = Path("outputs/gf7/transfer/results.json")
DEFAULT_TRANSFER_DATA = Path("outputs/gf7/web/transfer/data.json")


@dataclass(frozen=True)
class TransferPaths:
    jobs: Path = report.DEFAULT_JOBS
    gold: Path = report.DEFAULT_GOLD
    base_data: Path = DEFAULT_BASE_DATA
    rows: Path = DEFAULT_TRANSFER_ROWS
    cards: Path = report.DEFAULT_CARDS
    results: Path = DEFAULT_TRANSFER_RESULTS
    data: Path = DEFAULT_TRANSFER_DATA


def _method_label(method: report.Method) -> str:
    if method is report.Method.BLIND:
        return BLIND_LABEL
    return report.METHOD_LABELS[method]


def _load_source_texts(jobs_raw: object, gold_raw: object) -> dict[tuple[str, report.Goal], str]:
    if not isinstance(jobs_raw, list) or not isinstance(gold_raw, dict):
        raise ValueError("Invalid jobs.json or gold.json format")
    job_ids = [job["id"] for job in jobs_raw]
    if len(set(job_ids)) != len(job_ids) or set(job_ids) != set(gold_raw):
        raise ValueError("jobs.json and gold.json keys mismatch")
    source_texts: dict[tuple[str, report.Goal], str] = {}
    for job in jobs_raw:
        key = (job["house"], report.Goal(gold_raw[job["id"]]))
        if key in source_texts:
            raise ValueError(f"Duplicate job for {key[0]}/{key[1].value}")
        source_texts[key] = job["text"]
    houses = {hid for hid, _ in source_texts}
    if houses != SOURCE_HOUSES:
        raise ValueError("jobs.json must cover exactly h01..h12")
    return source_texts


def _load_first_decisions(
    paths: TransferPaths,
) -> dict[str, dict[report.Goal, dict]]:
    """Читает первые решения blind/keyword/oracle из web/data.json по исходным домам h01…h12."""
    source_texts = _load_source_texts(report._load_json(paths.jobs), report._load_json(paths.gold))
    base_data = report._load_json(paths.base_data)
    if not isinstance(base_data, dict) or not isinstance(base_data.get("houses"), list):
        raise ValueError("Invalid web/data.json format")

    by_source: dict[str, dict[report.Goal, dict]] = {}
    for house in base_data["houses"]:
        hid = house["id"]
        if hid in by_source:
            raise ValueError(f"Duplicate source house in web/data.json: {hid}")
        slot: dict[report.Goal, dict] = {}
        for item in house["jobs"]:
            goal = report.Goal(item["goal"])
            key = (hid, goal)
            if key not in source_texts:
                raise ValueError(f"Unexpected source job in web/data.json: {hid}/{goal.value}")
            if item["text"] != source_texts[key]:
                raise ValueError(f"Text mismatch for {hid}/{goal.value}")
            runs = item["runs"]
            blind_g = report.Goal(runs["blind"]["goal"])
            kw_g = report.Goal(runs["keyword"]["goal"])
            oracle_g = report.Goal(runs["oracle"]["goal"])
            if oracle_g is not goal:
                raise ValueError(f"Oracle mismatch for {hid}/{goal.value}: {oracle_g.value}")
            slot[goal] = {
                "text": source_texts[key],
                "blind": blind_g,
                "keyword": kw_g,
                "oracle": oracle_g,
            }
        if set(slot) != set(report.CORE_GOALS):
            raise ValueError(f"Source house {hid} does not have all 3 goals")
        by_source[hid] = slot
    if set(by_source) != SOURCE_HOUSES:
        raise ValueError("web/data.json must cover exactly h01..h12")
    return by_source


def _eval_house_methods(
    hid: str,
    row: dict,
    decisions: dict[report.Goal, dict],
) -> tuple[list[dict], dict[report.Method, list[dict]], dict[report.Goal, float]]:
    house_jobs: list[dict] = []
    records: dict[report.Method, list[dict]] = {m: [] for m in TRANSFER_METHODS}
    all9_map: dict[report.Goal, float] = {}

    for true_goal in report.CORE_GOALS:
        info = decisions[true_goal]
        b_idx = report.INDEX_BY_GOAL[info["blind"]]
        k_idx = report.INDEX_BY_GOAL[info["keyword"]]
        o_idx = report.INDEX_BY_GOAL[info["oracle"]]
        specs = (
            (report.Method.BLIND, policy.ids(b_idx, b_idx), info["blind"]),
            (report.Method.FIXED, list(report.FIXED_ATTEMPTS), report.Goal.BALANCE),
            (report.Method.KEYWORD, policy.ids(k_idx, k_idx), info["keyword"]),
            (report.Method.ORACLE, policy.ids(o_idx, o_idx), info["oracle"]),
        )
        job_runs: dict[str, dict] = {}
        for method, attempts, perceived in specs:
            run_data, meta = report._simulate_run(row, attempts, perceived, true_goal)
            job_runs[method.value] = {
                "goal": perceived.value,
                "second": perceived.value,
                "steps": run_data["steps"],
                "score": run_data["score"],
            }
            records[method].append(
                {
                    "house": hid,
                    "job": f"{hid}-{true_goal.value}",
                    "true_goal": true_goal,
                    "perceived_goal": perceived,
                    "switched": False,
                    "seconds": None,
                    **meta,
                }
            )
        all9_map[true_goal] = report._evaluate_all9(row, true_goal)
        house_jobs.append({"goal": true_goal.value, "text": info["text"], "runs": job_runs})
    return house_jobs, records, all9_map


def _find_first_three_useful(records: list[dict]) -> str | None:
    by_house: dict[str, list[dict]] = {}
    for rec in records:
        by_house.setdefault(rec["house"], []).append(rec)
    for hid in sorted(by_house):
        items = by_house[hid]
        distinct = len({x["final_fixed"] for x in items})
        if distinct == 3 and all(x["score"] > report.EPS for x in items):
            return hid
    return None


def _has_three_distinct_reachable(row: dict) -> bool:
    """Есть ли три РАЗНЫЕ допустимые геометрии из 9 правок, по одной на улучшение каждой цели."""
    base_res = row["base"]["result"]
    candidates: dict[report.Goal, set[str]] = {g: set() for g in report.CORE_GOALS}
    for trial in row["trials"]:
        if not trial.get("ok"):
            continue
        fixed_key = json.dumps(trial["project"]["input"]["fixed"], sort_keys=True)
        for goal in report.CORE_GOALS:
            if report.score_goal(base_res, trial["result"], goal) > report.EPS:
                candidates[goal].add(fixed_key)
    for combo in product(*(candidates[g] for g in report.CORE_GOALS)):
        if len(set(combo)) == len(report.CORE_GOALS):
            return True
    return False


def _summarize_all9(all9_rows: list[tuple[dict[report.Goal, float], bool]]) -> dict:
    vals = [v for row, _ in all9_rows for v in row.values()]
    by_goal: dict[str, float] = {}
    reachable: dict[str, int] = {}
    for g in report.CORE_GOALS:
        gs = [row[g] for row, _ in all9_rows]
        by_goal[g.value] = round(sum(gs) / len(gs), 4)
        reachable[g.value] = sum(1 for v in gs if v > report.EPS)
    # Улучшения отдельно по всем трём целям — они могут опираться на одну и ту же геометрию.
    three_reachable = sum(
        1 for row, _ in all9_rows if all(row[g] > report.EPS for g in report.CORE_GOALS)
    )
    three_distinct = sum(1 for _, distinct in all9_rows if distinct)
    return {
        "mean": round(sum(vals) / len(vals), 4),
        "improved": sum(1 for v in vals if v > report.EPS),
        "ge_5": sum(1 for v in vals if v >= 5.0 - 1e-9),
        "by_goal": by_goal,
        "reachable_by_goal": reachable,
        "houses_three_reachable": three_reachable,
        "houses_three_distinct_reachable": three_distinct,
    }


def build_transfer(paths: TransferPaths) -> tuple[dict, dict]:
    """Строит transfer/results.json и web/transfer/data.json для h13…h48."""
    by_source = _load_first_decisions(paths)
    by_method: dict[report.Method, list[dict]] = {m: [] for m in TRANSFER_METHODS}
    all9_rows: list[tuple[dict[report.Goal, float], bool]] = []
    houses_out: list[dict] = []

    for h_num in range(TRANSFER_START, TRANSFER_END + 1):
        hid = f"h{h_num:02d}"
        src_id = f"h{(h_num - 1) % 12 + 1:02d}"
        if src_id not in by_source:
            raise ValueError(f"Missing source decisions for {src_id}")
        row = report._validate_row(report._load_json(paths.rows / f"{hid}.json"), hid)
        house_jobs, recs, all9_map = _eval_house_methods(hid, row, by_source[src_id])
        for method in TRANSFER_METHODS:
            by_method[method].extend(recs[method])
        all9_rows.append((all9_map, _has_three_distinct_reachable(row)))
        houses_out.append(
            {
                "id": hid,
                "title": report._load_card_title(paths.cards, hid),
                "base": {
                    "project": row["base"]["project"],
                    "result": report._compact_result(row["base"]["result"]),
                },
                "jobs": house_jobs,
            }
        )

    methods_summary = {}
    for m in TRANSFER_METHODS:
        item = report._summarize_method(m, by_method[m])
        item["label"] = _method_label(m)
        methods_summary[m.value] = item

    first_demo = _find_first_three_useful(by_method[report.Method.BLIND])
    three_count = methods_summary["blind"]["houses_three_useful"]
    demo_note = (
        f"три разных улучшения получены на {three_count} домах, первый дом — {first_demo}"
        if first_demo
        else "домов с тремя разными улучшениями при выборе цели Qwen нет"
    )
    summary_text = (
        f"Перенос на {TRANSFER_HOUSES} домов (h13…h48) по три просьбы ({TRANSFER_JOBS} прогонов). "
        f"Используется только выбор цели Qwen без повторного вызова. "
        f"Среднее улучшение: {BLIND_LABEL} {methods_summary['blind']['mean']:.2f}%, "
        f"универсальный {methods_summary['fixed']['mean']:.2f}%, "
        f"правила {methods_summary['keyword']['mean']:.2f}%, "
        f"эталон {methods_summary['oracle']['mean']:.2f}%. "
        f"Итог: {demo_note}."
    )
    results = {
        "houses_count": TRANSFER_HOUSES,
        "jobs_count": TRANSFER_JOBS,
        "methods": methods_summary,
        "all9": _summarize_all9(all9_rows),
        "first_three_useful_blind": first_demo,
        "summary": summary_text,
    }
    web_data = {
        "summary": summary_text,
        "methods": [
            {
                "id": m.value,
                "label": _method_label(m),
                "mean": methods_summary[m.value]["mean"],
                "improved": methods_summary[m.value]["improved"],
            }
            for m in TRANSFER_METHODS
        ],
        "houses": houses_out,
    }
    report._write_atomic(paths.results, results)
    report._write_atomic(paths.data, web_data)
    return results, web_data


def _parse_args(argv: list[str] | None = None) -> TransferPaths:
    parser = argparse.ArgumentParser(description="GF7 transfer evaluation (h13..h48)")
    parser.add_argument("--jobs", type=Path, default=report.DEFAULT_JOBS)
    parser.add_argument("--gold", type=Path, default=report.DEFAULT_GOLD)
    parser.add_argument("--base-data", type=Path, default=DEFAULT_BASE_DATA)
    parser.add_argument("--rows", type=Path, default=DEFAULT_TRANSFER_ROWS)
    parser.add_argument("--cards", type=Path, default=report.DEFAULT_CARDS)
    parser.add_argument("--results", type=Path, default=DEFAULT_TRANSFER_RESULTS)
    parser.add_argument("--data", type=Path, default=DEFAULT_TRANSFER_DATA)
    ns = parser.parse_args(argv)
    return TransferPaths(
        jobs=ns.jobs,
        gold=ns.gold,
        base_data=ns.base_data,
        rows=ns.rows,
        cards=ns.cards,
        results=ns.results,
        data=ns.data,
    )


def main(argv: list[str] | None = None) -> None:
    paths = _parse_args(argv)
    results, _ = build_transfer(paths)
    print(results["summary"])


if __name__ == "__main__":
    main()

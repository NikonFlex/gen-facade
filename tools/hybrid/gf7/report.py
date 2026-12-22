"""Агрегация результатов и сборка data.json для пилота GF7."""

import argparse
import json
import math
import random
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from tools.hybrid.gf7 import policy

EPS = 1e-6
EXPECTED_HOUSES = 12
EXPECTED_JOBS = 36
FIXED_ATTEMPTS = (0, 5, 7)
BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_SEED = 782

DEFAULT_JOBS = Path("outputs/gf7/jobs.json")
DEFAULT_GOLD = Path("outputs/gf7/gold.json")
DEFAULT_CHOICES = Path("outputs/gf7/choices")
DEFAULT_ROWS = Path("outputs/gf7/rows")
DEFAULT_CARDS = Path("outputs/gf7/series471/source/houses")
DEFAULT_RESULTS = Path("outputs/gf7/results.json")
DEFAULT_DATA = Path("outputs/gf7/web/data.json")


class Goal(Enum):
    LIGHT = "light"
    PRIVACY = "privacy"
    GARDEN = "garden"
    BALANCE = "balance"


class Method(Enum):
    AGENT = "agent"
    FIXED = "fixed"
    KEYWORD = "keyword"
    BLIND = "blind"
    ORACLE = "oracle"


CORE_GOALS = (Goal.LIGHT, Goal.PRIVACY, Goal.GARDEN)
GOAL_BY_INDEX = {0: Goal.LIGHT, 1: Goal.PRIVACY, 2: Goal.GARDEN}
INDEX_BY_GOAL = {g: idx for idx, g in GOAL_BY_INDEX.items()}
METHOD_LABELS = {
    Method.AGENT: "Qwen (агент)",
    Method.FIXED: "Универсальный алгоритм",
    Method.KEYWORD: "Правила по тексту",
    Method.BLIND: "Без обратной связи",
    Method.ORACLE: "Эталонная цель",
}
METHOD_ORDER = (Method.AGENT, Method.FIXED, Method.KEYWORD, Method.BLIND, Method.ORACLE)


@dataclass(frozen=True)
class ReportPaths:
    jobs: Path = DEFAULT_JOBS
    gold: Path = DEFAULT_GOLD
    choices: Path = DEFAULT_CHOICES
    rows: Path = DEFAULT_ROWS
    cards: Path = DEFAULT_CARDS
    results: Path = DEFAULT_RESULTS
    data: Path = DEFAULT_DATA


def _write_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _load_json(path: Path) -> object:
    if not path.is_file():
        raise FileNotFoundError(f"Missing required file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _pct_growth(base: float, val: float) -> float:
    if base <= 0.0:
        return 0.0
    raw = 100.0 * (val - base) / base
    return min(100.0, raw)


def _pct_reduction(base: float, val: float) -> float:
    if base <= 0.0:
        return 0.0
    raw = 100.0 * (base - val) / base
    return min(100.0, raw)


def score_goal(base_res: dict, res: dict, goal: Goal) -> float:
    """Процент улучшения относительно базы; потолок 100, отрицательные значения сохраняются."""
    if goal is Goal.LIGHT:
        return _pct_growth(float(base_res["living"]), float(res["living"]))
    if goal is Goal.PRIVACY:
        return _pct_reduction(float(base_res["privateRays"]), float(res["privateRays"]))
    if goal is Goal.GARDEN:
        return _pct_growth(float(base_res["garden"]), float(res["garden"]))
    vals = [score_goal(base_res, res, g) for g in CORE_GOALS]
    return sum(vals) / len(vals)


def _compact_result(res: dict) -> dict:
    return {
        "living": float(res["living"]),
        "privateRays": float(res["privateRays"]),
        "garden": float(res["garden"]),
    }


def _simulate_run(
    row: dict,
    attempts: list[int],
    perceived: Goal,
    true_goal: Goal,
) -> tuple[dict, dict]:
    base_res = row["base"]["result"]
    best_perceived = 0.0
    best_true = 0.0
    best_project = row["base"]["project"]
    steps: list[dict] = []
    refusals = 0
    accepted_count = 0

    for aid in attempts:
        trial = row["trials"][aid]
        ok = bool(trial.get("ok"))
        accepted = False
        if not ok:
            refusals += 1
            step_obj: dict = {
                "id": aid,
                "label": trial["label"],
                "ok": False,
                "accepted": False,
                "score": best_true,
                "project": None,
                "reason": str(trial.get("reason", "отказ проверки")),
            }
        else:
            t_res = trial["result"]
            p_score = score_goal(base_res, t_res, perceived)
            if p_score > best_perceived + EPS:
                best_perceived = p_score
                best_true = score_goal(base_res, t_res, true_goal)
                best_project = trial["project"]
                accepted = True
                accepted_count += 1
            step_obj = {
                "id": aid,
                "label": trial["label"],
                "ok": True,
                "accepted": accepted,
                "score": best_true,
                "project": trial["project"] if accepted else None,
                "result": _compact_result(t_res),
            }
        steps.append(step_obj)

    meta = {
        "score": best_true,
        "refusals": refusals,
        "accepted": accepted_count,
        "final_fixed": json.dumps(best_project["input"]["fixed"], sort_keys=True),
    }
    return {"steps": steps, "score": best_true}, meta


def _validate_row(row: object, house_id: str) -> dict:
    if not isinstance(row, dict) or not {"base", "trials"}.issubset(row.keys()):
        raise ValueError(f"Row {house_id} missing base/trials")
    trials = row["trials"]
    if not isinstance(trials, list) or len(trials) != 9:
        raise ValueError(f"House {house_id} must have exactly 9 trials")
    for idx, t in enumerate(trials):
        if t.get("id") != idx:
            raise ValueError(f"House {house_id} trial index mismatch at {idx}")
    return row


def _validate_choice(choice: object, job: dict, row: dict) -> dict:
    jid = job["id"]
    if not isinstance(choice, dict):
        raise ValueError(f"Choice {jid} must be a JSON object")
    if choice.get("id") != jid:
        raise ValueError(f"Choice id mismatch for {jid}")
    logits = choice.get("logits", [])
    prompts = choice.get("prompts", [])
    if len(logits) != 2 or len(prompts) != 2:
        raise ValueError(f"Choice {jid} must have 2 prompts and 2 logits")
    goal_idx = policy.choose(logits[0])
    if choice.get("goal") != goal_idx:
        raise ValueError(f"Choice {jid} goal does not match logits[0]")
    second_idx = policy.choose(logits[1])
    if choice.get("second") != second_idx:
        raise ValueError(f"Choice {jid} second does not match logits[1]")
    exp_p1 = policy.first_prompt(job["text"])
    if prompts[0] != exp_p1:
        raise ValueError(f"Choice {jid} first prompt mismatch")
    first_trial = row["trials"][3 * goal_idx]
    exp_p2 = policy.second_prompt(job["text"], goal_idx, row["base"]["result"], first_trial)
    if prompts[1] != exp_p2:
        raise ValueError(f"Choice {jid} second prompt mismatch")
    exp_kw = policy.keyword(job["text"])
    if choice.get("keyword") != exp_kw:
        raise ValueError(f"Choice {jid} keyword mismatch")
    return choice


def _bootstrap_ci(diffs: list[float]) -> dict:
    if not diffs:
        return {"mean": 0.0, "low": 0.0, "high": 0.0, "n_houses": 0}
    rng = random.Random(BOOTSTRAP_SEED)  # noqa: S311 - statistical bootstrap, not crypto
    n = len(diffs)
    means = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(BOOTSTRAP_SAMPLES))
    low = means[int(0.025 * (BOOTSTRAP_SAMPLES - 1))]
    high = means[int(0.975 * (BOOTSTRAP_SAMPLES - 1))]
    mean = sum(diffs) / n
    if not all(math.isfinite(x) for x in (mean, low, high)):
        raise ValueError("Non-finite bootstrap value")
    return {
        "mean": round(mean, 4),
        "low": round(low, 4),
        "high": round(high, 4),
        "n_houses": n,
    }


def _house_subgroup(house_id: str) -> str:
    digits = "".join(ch for ch in house_id if ch.isdigit())
    num = int(digits) if digits else 0
    if 1 <= num <= 4:
        return "direct"
    if 5 <= num <= 8:
        return "indirect"
    if 9 <= num <= 12:
        return "distract"
    return "other"


def _subgroup_accuracy(records: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for group in ("direct", "indirect", "distract"):
        sub = [r for r in records if _house_subgroup(r["house"]) == group]
        hits = sum(1 for r in sub if r["perceived_goal"] is r["true_goal"])
        out[group] = {
            "correct": hits,
            "count": len(sub),
            "accuracy": round(hits / len(sub), 4) if sub else 0.0,
        }
    return out


def _summarize_method(
    method: Method,
    records: list[dict],
) -> dict:
    scores = [r["score"] for r in records]
    n = len(records)
    improved = sum(1 for s in scores if s > EPS)
    ge_5 = sum(1 for s in scores if s >= 5.0 - 1e-9)
    by_goal = {}
    for g in CORE_GOALS:
        gs = [r["score"] for r in records if r["true_goal"] is g]
        by_goal[g.value] = {
            "mean": round(sum(gs) / len(gs), 4) if gs else 0.0,
            "improved": sum(1 for s in gs if s > EPS),
            "ge_5": sum(1 for s in gs if s >= 5.0 - 1e-9),
            "count": len(gs),
        }
    by_house: dict[str, list[dict]] = {}
    for r in records:
        by_house.setdefault(r["house"], []).append(r)
    distinct_total = sum(len({x["final_fixed"] for x in items}) for items in by_house.values())
    three_useful = sum(
        1
        for items in by_house.values()
        if len({x["final_fixed"] for x in items}) == 3 and all(x["score"] > EPS for x in items)
    )
    secs = [r["seconds"] for r in records if r["seconds"] is not None]
    out = {
        "id": method.value,
        "label": METHOD_LABELS[method],
        "mean": round(sum(scores) / n, 4),
        "improved": improved,
        "improved_rate": round(improved / n, 4),
        "ge_5": ge_5,
        "ge_5_rate": round(ge_5 / n, 4),
        "refusals": sum(r["refusals"] for r in records),
        "switches": sum(1 for r in records if r["switched"]),
        "distinct_geometries": distinct_total,
        "houses_three_useful": three_useful,
        "by_goal": by_goal,
    }
    if method in (Method.AGENT, Method.BLIND, Method.KEYWORD, Method.ORACLE):
        hits = sum(1 for r in records if r["perceived_goal"] is r["true_goal"])
        out["goal_accuracy"] = round(hits / n, 4)
    if method in (Method.AGENT, Method.KEYWORD):
        out["by_subgroup"] = _subgroup_accuracy(records)
    if secs:
        out["mean_seconds"] = round(sum(secs) / len(secs), 4)
        out["total_seconds"] = round(sum(secs), 4)
    if method is Method.FIXED:
        out["attempts_template"] = list(FIXED_ATTEMPTS)
    return out


def _evaluate_all9(row: dict, true_goal: Goal) -> float:
    base_res = row["base"]["result"]
    best = 0.0
    for trial in row["trials"]:
        if trial.get("ok"):
            val = score_goal(base_res, trial["result"], true_goal)
            if val > best:
                best = val
    return best


def _load_card_title(cards_dir: Path, house_id: str) -> str:
    card_path = cards_dir / house_id / "card.json"
    if not card_path.is_file():
        return house_id
    card = json.loads(card_path.read_text(encoding="utf-8"))
    label = str(card.get("label", house_id)).strip() or house_id
    scheme = str(card.get("scheme", "")).strip()
    return f"{house_id} · {label} ({scheme})" if scheme else f"{house_id} · {label}"


def _load_and_validate_inputs(paths: ReportPaths) -> tuple[list[dict], dict[str, Goal]]:
    jobs_raw = _load_json(paths.jobs)
    gold_raw = _load_json(paths.gold)
    if not isinstance(jobs_raw, list) or len(jobs_raw) != EXPECTED_JOBS:
        raise ValueError(f"Expected exactly {EXPECTED_JOBS} jobs in {paths.jobs}")
    if not isinstance(gold_raw, dict) or len(gold_raw) != EXPECTED_JOBS:
        raise ValueError(f"Expected exactly {EXPECTED_JOBS} entries in {paths.gold}")
    gold: dict[str, Goal] = {}
    houses_goals: dict[str, set[Goal]] = {}
    for job in jobs_raw:
        jid = job["id"]
        if jid not in gold_raw:
            raise ValueError(f"Missing gold label for job {jid}")
        g = Goal(gold_raw[jid])
        if g not in CORE_GOALS:
            raise ValueError(f"Invalid gold goal for {jid}: {g}")
        gold[jid] = g
        houses_goals.setdefault(job["house"], set()).add(g)
    if len(houses_goals) != EXPECTED_HOUSES:
        raise ValueError(f"Expected {EXPECTED_HOUSES} houses, got {len(houses_goals)}")
    for hid, gset in houses_goals.items():
        if gset != set(CORE_GOALS):
            raise ValueError(f"House {hid} does not have all 3 goals: {gset}")
    return jobs_raw, gold


def build_report(paths: ReportPaths) -> tuple[dict, dict]:
    """Строит results.json и web/data.json атомарно и возвращает оба словаря."""
    jobs, gold = _load_and_validate_inputs(paths)
    by_method: dict[Method, list[dict]] = {m: [] for m in METHOD_ORDER}
    all9_scores: list[dict] = []
    houses_map: dict[str, dict] = {}
    rows_cache: dict[str, dict] = {}

    for job in jobs:
        hid = job["house"]
        jid = job["id"]
        true_goal = gold[jid]
        if hid not in rows_cache:
            rows_cache[hid] = _validate_row(_load_json(paths.rows / f"{hid}.json"), hid)
        row = rows_cache[hid]
        choice = _validate_choice(_load_json(paths.choices / f"{jid}.json"), job, row)
        if hid not in houses_map:
            houses_map[hid] = {
                "id": hid,
                "title": _load_card_title(paths.cards, hid),
                "base": {
                    "project": row["base"]["project"],
                    "result": _compact_result(row["base"]["result"]),
                },
                "jobs": [],
            }

        q_goal_idx = int(choice["goal"])
        q_second_idx = int(choice["second"])
        kw_idx = int(choice["keyword"])
        gold_idx = INDEX_BY_GOAL[true_goal]
        secs = choice.get("seconds", [0.0, 0.0])

        q_goal = GOAL_BY_INDEX[q_goal_idx]
        q_second = GOAL_BY_INDEX[q_second_idx]
        kw_goal = GOAL_BY_INDEX[kw_idx]
        specs = (
            (
                Method.AGENT,
                policy.ids(q_goal_idx, q_second_idx),
                q_goal,
                q_second,
                float(secs[0] + secs[1]),
            ),
            (Method.FIXED, list(FIXED_ATTEMPTS), Goal.BALANCE, Goal.BALANCE, None),
            (Method.KEYWORD, policy.ids(kw_idx, kw_idx), kw_goal, kw_goal, None),
            (Method.BLIND, policy.ids(q_goal_idx, q_goal_idx), q_goal, q_goal, float(secs[0])),
            (Method.ORACLE, policy.ids(gold_idx, gold_idx), true_goal, true_goal, None),
        )

        job_runs: dict[str, dict] = {}
        for method, attempts, perceived, second_g, sec in specs:
            run_data, meta = _simulate_run(row, attempts, perceived, true_goal)
            job_runs[method.value] = {
                "goal": perceived.value,
                "second": second_g.value,
                "steps": run_data["steps"],
                "score": run_data["score"],
            }
            by_method[method].append(
                {
                    "house": hid,
                    "job": jid,
                    "true_goal": true_goal,
                    "perceived_goal": perceived,
                    "switched": second_g is not perceived,
                    "seconds": sec,
                    **meta,
                }
            )

        all9_scores.append({"goal": true_goal, "score": _evaluate_all9(row, true_goal)})
        houses_map[hid]["jobs"].append(
            {"goal": true_goal.value, "text": job["text"], "runs": job_runs}
        )

    methods_summary = {m.value: _summarize_method(m, by_method[m]) for m in METHOD_ORDER}
    house_ids = sorted(houses_map)

    def house_avg(method: Method) -> list[float]:
        return [
            sum(r["score"] for r in by_method[method] if r["house"] == hid) / 3.0
            for hid in house_ids
        ]

    agent_h = house_avg(Method.AGENT)
    blind_h = house_avg(Method.BLIND)
    keyword_h = house_avg(Method.KEYWORD)
    paired_ci = {
        f"agent_vs_{other.value}": _bootstrap_ci(
            [a - b for a, b in zip(agent_h, house_avg(other), strict=True)]
        )
        for other in (Method.FIXED, Method.KEYWORD, Method.BLIND, Method.ORACLE)
    }
    paired_ci["blind_vs_keyword"] = _bootstrap_ci(
        [a - b for a, b in zip(blind_h, keyword_h, strict=True)]
    )
    all9_vals = [x["score"] for x in all9_scores]
    all9_summary = {
        "mean": round(sum(all9_vals) / len(all9_vals), 4),
        "improved": sum(1 for v in all9_vals if v > EPS),
        "ge_5": sum(1 for v in all9_vals if v >= 5.0 - 1e-9),
        "by_goal": {
            g.value: round(
                sum(x["score"] for x in all9_scores if x["goal"] is g)
                / sum(1 for x in all9_scores if x["goal"] is g),
                4,
            )
            for g in CORE_GOALS
        },
    }

    goal_rank = {g.value: idx for idx, g in enumerate(CORE_GOALS)}
    for h_obj in houses_map.values():
        h_obj["jobs"].sort(key=lambda j: goal_rank[j["goal"]])

    summary_text = (
        f"12 домов × 3 задания = 36 прогонов. Средний балл (% улучшения): "
        f"Qwen {methods_summary['agent']['mean']:.2f}%, "
        f"универсальный {methods_summary['fixed']['mean']:.2f}%, "
        f"правила {methods_summary['keyword']['mean']:.2f}%, "
        f"без перепланирования {methods_summary['blind']['mean']:.2f}%, "
        f"эталон {methods_summary['oracle']['mean']:.2f}%."
    )
    results = {
        "jobs_count": EXPECTED_JOBS,
        "houses_count": EXPECTED_HOUSES,
        "summary": summary_text,
        "methods": methods_summary,
        "paired_ci": paired_ci,
        "all9": all9_summary,
    }
    web_data = {
        "summary": summary_text,
        "methods": [
            {
                "id": m.value,
                "label": METHOD_LABELS[m],
                "mean": methods_summary[m.value]["mean"],
                "improved": methods_summary[m.value]["improved"],
            }
            for m in METHOD_ORDER
        ],
        "houses": [houses_map[hid] for hid in house_ids],
    }

    _write_atomic(paths.results, results)
    _write_atomic(paths.data, web_data)
    return results, web_data


def _parse_args(argv: list[str] | None = None) -> ReportPaths:
    parser = argparse.ArgumentParser(description="GF7 report and gallery data builder")
    parser.add_argument("--jobs", type=Path, default=DEFAULT_JOBS)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--choices", type=Path, default=DEFAULT_CHOICES)
    parser.add_argument("--rows", type=Path, default=DEFAULT_ROWS)
    parser.add_argument("--cards", type=Path, default=DEFAULT_CARDS)
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ns = parser.parse_args(argv)
    return ReportPaths(
        jobs=ns.jobs,
        gold=ns.gold,
        choices=ns.choices,
        rows=ns.rows,
        cards=ns.cards,
        results=ns.results,
        data=ns.data,
    )


def main(argv: list[str] | None = None) -> None:
    paths = _parse_args(argv)
    results, _ = build_report(paths)
    print(results["summary"])


if __name__ == "__main__":
    main()

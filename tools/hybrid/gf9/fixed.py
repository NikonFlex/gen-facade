"""Blind fixed-order control for GF9: fit one order per request on train only."""

import sys
from statistics import mean

from tools.hybrid.gf9 import policy, results

METHOD = "fixed"
LABEL = "Единый порядок"


def _row_by_action(doc, action):
    key = tuple(sorted(action.items()))
    for item in doc["rows"]:
        if tuple(sorted(item["action"].items())) == key:
            return item["result"]
    raise KeyError(f"Missing action {action} in house {doc['id']}")


def choose_theme(docs, material):
    themes = [p["theme"] for p in policy.PAINT if p["material"] == material]

    def score(item):
        idx, theme = item
        action = dict(policy.GEOMETRY[0], material=material, theme=theme)
        values = []
        full = 0
        for doc in docs:
            res = _row_by_action(doc, action)
            val = float(res["finish"][material]) if res["ok"] else 0.0
            values.append(val)
            if res["ok"] and val == 100.0:
                full += 1
        return full, mean(values), -idx

    return max(enumerate(themes), key=score)[1]


def _geom_metrics(docs, geom, job):
    lights = []
    outside = 0
    for doc in docs:
        res = _row_by_action(doc, geom)
        permitted = res["ok"] and not (job["locked"] and res["outside"])
        if permitted:
            lights.append(policy.gain_score(doc["base"]["lux"], res["lux"], job["goal"]))
            outside += len(res["outside"])
        else:
            lights.append(0)
    return lights, outside


def choose_geometries(docs, job):
    pool = [
        (idx, geom)
        for idx, geom in enumerate(policy.GEOMETRY[1:])
        if not job["locked"] or geom["scope"] == 0
    ]
    best_light = [0] * len(docs)
    chosen = []
    remaining = list(pool)
    for _ in range(policy.BUDGET):

        def rank(item, best_light=best_light):
            idx, geom = item
            cand_light, outside = _geom_metrics(docs, geom, job)
            new_full = sum(
                prev < 100 and cand == 100
                for prev, cand in zip(best_light, cand_light, strict=True)
            )
            total_light = sum(
                max(prev, cand) for prev, cand in zip(best_light, cand_light, strict=True)
            )
            return new_full, total_light, -outside, -idx

        winner = max(remaining, key=rank)
        cand_light, _ = _geom_metrics(docs, winner[1], job)
        best_light = [max(p, c) for p, c in zip(best_light, cand_light, strict=True)]
        chosen.append(winner[1])
        remaining.remove(winner)
    return chosen


def plan_orders(docs):
    plans = []
    for job in policy.requests():
        theme = choose_theme(docs, job["material"])
        geoms = choose_geometries(docs, job)
        order = [dict(g, material=job["material"], theme=theme) for g in geoms]
        policy.validate(order, job)
        plans.append(dict(job=job, order=order))
    return plans


def choices(test_docs, plans, fixed_records):
    for plan, job in zip(plans, policy.requests(), strict=True):
        if plan["job"] != job:
            raise ValueError("Fixed order job mismatch")
        policy.validate(plan["order"], job)
    picks = {}
    for doc in test_docs:
        rec = fixed_records[doc["id"]]
        if rec["id"] != doc["id"]:
            raise ValueError("Wrong house in fixed record")
        for i, (plan, trace) in enumerate(zip(plans, rec["traces"], strict=True), 1):
            picks[f"{doc['id']}/{i}"] = results.pick(doc["base"], plan["job"], plan["order"], trace)
    return picks


def build_report(test_docs, plans, fixed_records, selected):
    picks = choices(test_docs, plans, fixed_records)
    if list(picks) != [j["id"] for j in selected]:
        raise ValueError("House order or job mismatch")
    jobs = [dict(id=j["id"], methods={**j["methods"], METHOD: picks[j["id"]]}) for j in selected]
    n = len(plans)
    unique = sum(r["unique"] for r in fixed_records.values())
    reused = sum(r["reused"] for r in fixed_records.values())
    return dict(
        method=METHOD,
        summary=results.summarize(jobs, METHOD, LABEL),
        net=results.summarize(jobs, "net", results.METHODS["net"]),
        pair=results.paired(jobs, "net", METHOD),
        baseline_a=mean(j["methods"]["base"]["a"] for j in jobs),
        requests=[
            {
                METHOD: results.summarize(jobs[i::n], METHOD, LABEL)["full"],
                "net": results.summarize(jobs[i::n], "net", results.METHODS["net"])["full"],
            }
            for i in range(n)
        ],
        unique=unique,
        reused=reused,
    )


def plan_cmd():
    docs = policy.panel("train")
    plans = plan_orders(docs)
    policy.save("fixed-order.json", plans)
    for i, entry in enumerate(plans, 1):
        print(i, entry["job"], entry["order"])


def report_cmd():
    plans = policy.read("fixed-order.json")
    test_docs = policy.panel("test")
    fixed_records = {doc["id"]: policy.read(f"fixed/{doc['id']}.json") for doc in test_docs}
    selected = policy.read("selected.json")
    report = build_report(test_docs, plans, fixed_records, selected)
    policy.save("fixed-selected.json", choices(test_docs, plans, fixed_records))
    path = policy.ROOT / "fixed-results.json"
    if path.exists():
        import json

        if json.loads(json.dumps(report)) != policy.read(path.name):
            raise ValueError("Recomputed fixed results differ")
    else:
        policy.save(path.name, report)
    print(report)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args == ["plan"]:
        plan_cmd()
    elif args == ["report"]:
        report_cmd()
    else:
        print("Usage: python3 -m tools.hybrid.gf9.fixed <plan|report>", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()

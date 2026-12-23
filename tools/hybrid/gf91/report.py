"""Read the paid traces first. Check them against the separate diagnostic sweep."""

from collections import Counter

import numpy

from tools.hybrid.gf9 import policy, results
from tools.hybrid.gf91 import orders

METHODS = [*orders.LABELS, "risk"]


def description(doc, action, result):
    group = action["scope"]
    if group == 0:
        label = "все гостиные"
    elif group == 1:
        label = "гостиные и связанные окна"
    else:
        label = f"гостиные, стена {doc['walls'][(group - 2) % len(doc['walls'])] + 1}"
    return results.describe(dict(action, scope=0), result) + " · " + label


def pick(doc, job, actions, trace):
    orders.validate(doc, job, actions)
    if not 1 <= len(trace) <= policy.BUDGET:
        raise ValueError("Invalid trace length")
    base = doc["base"]
    best = results.proposal(base, job, None, base)
    history, errors = [], []
    for a, r in zip(actions[:len(trace)], trace, strict=True):
        if best["s"] == 100:
            raise ValueError("Attempt after success")
        text = description(doc, a, r)
        if not r["ok"]:
            errors.append(r["reason"])
            history.append(f"{text}. Отказ — {r['reason']}")
            continue
        results.check_result(base, r, job)
        p = results.proposal(base, job, a, r)
        p["action"] = text
        history.append(f"{text}. Свет {p['gain']:+.1f}%, отделка {p['finish']:.1f}%.")
        best = max(best, p, key=results.utility)
    if len(trace) < policy.BUDGET and best["s"] != 100:
        raise ValueError("Premature stop")
    return dict(best, first=best["s"] == 100 and len(trace) == 1, attempts=history, refusals=errors)


def attainable(base, job, rows):
    ids = [i for i in orders.allowed(job)
           if rows[i]["ok"] and results.metrics(base, rows[i], job)["s"] == 100]
    return bool(ids), any(i % 4 < 2 for i in ids), any(not rows[i]["outside"] for i in ids)


def check_sweep(doc, sweep):
    if sweep["id"] != doc["id"]:
        raise ValueError("Wrong house")
    if sweep["unique"] != 3 * len({g["alias"] for g in doc["groups"]}):
        raise ValueError("Incorrect count of distinct projects")
    for material, rows in sweep["outcomes"].items():
        for g, r in zip(doc["groups"], rows, strict=True):
            if r != rows[g["alias"]]:
                raise ValueError("Different results for duplicate inputs")
            if r["ok"]:
                results.check_result(doc["base"], r, dict(locked=g["scope"] != 1))
                if r["material"] != material or not r["windows"]:
                    raise ValueError("Unapplied edit")


def compare(doc, plan, traces, rows):
    job = plan["job"]
    base = doc["base"]
    methods = {"base": dict(results.proposal(base, job, None, base), attempts=[])}
    catalogue = orders.catalogue(job)
    if set(plan["methods"]) != set(METHODS) or set(traces) != set(METHODS):
        raise ValueError("Missing or unexpected strategy")
    for name in METHODS:
        commands = plan["methods"][name]
        trace = traces[name]
        picked = pick(doc, job, commands, trace)
        if [rows[catalogue.index(a)] for a in commands[:len(trace)]] != trace:
            raise ValueError("Trace differs from sweep")
        methods[name] = picked
    return methods


def collect(doc, plans):
    name = doc["id"]
    paid = orders.read(f"trials/{name}.json")
    sweep = orders.read(f"sweep/{name}.json")
    check_sweep(doc, sweep)
    if paid["id"] != name:
        raise ValueError("Trace from a different house")
    jobs = []
    used = set()
    cases = zip(orders.JOBS, plans, paid["traces"], strict=True)
    for i, (job, plan, traces) in enumerate(cases, 1):
        if job != plan["job"]:
            raise ValueError("Order of jobs changed")
        rows = sweep["outcomes"][job["material"]]
        methods = compare(doc, plan, traces, rows)
        for key, actions in plan["methods"].items():
            for a in actions[:len(traces[key])]:
                index = orders.catalogue(job).index(a)
                used.add((job["material"], doc["groups"][index]["alias"]))
        jobs.append(dict(id=f"{name}/{i}", request=results.phrase(job), **job, methods=methods,
                         limits=attainable(doc["base"], job, rows)))
    if paid["unique"] != len(used):
        raise ValueError("Incorrect paid count")
    return jobs, len(used), sweep["unique"]


def detail(jobs, name):
    rows = [j["methods"][name] for j in jobs]
    full = [r for r in rows if r["s"] == 100]
    local = [r for r in full if r["raw"]["scope"] >= 2]
    attempts = Counter(len(r["attempts"]) for r in full)
    return dict(
        new_full=[attempts[i] for i in range(1, 5)],
        repeated=sum(len(set(r["refusals"])) < len(r["refusals"]) for r in rows),
        local_full=len(local), local_by_wall=Counter(r["raw"]["scope"] for r in local),
        full_by_job=[sum(r["s"] == 100 for r in rows[i::10]) for i in range(10)],
        full_no_consent=sum(not r["outside"] for r in full),
        all_consent=sum(bool(r["outside"]) for r in rows),
        missed=sum(j["limits"][0] and j["methods"][name]["s"] < 100 for j in jobs),
    )


def bounds(limits):
    values = numpy.array(limits, dtype=int)
    return dict(total=len(limits), full=int(values[:, 0].sum()), wide=int(values[:, 1].sum()),
                no_consent=int(values[:, 2].sum()),
                by_job=values.reshape(-1, 10, 3).sum(0).tolist())


def summary(jobs):
    clean = [dict(methods={k: dict(s=0 if r["outside"] else r["s"])
                           for k, r in j["methods"].items()}) for j in jobs]
    others = [k for k in METHODS if k != "net"]
    return dict(
        summary=[results.summarize(jobs, k, v) for k, v in orders.LABELS.items()],
        risk=results.summarize(jobs, "risk", "Порядок с оценкой рисков"),
        details={m: detail(jobs, m) for m in METHODS},
        pairs={"net_" + m: results.paired(jobs, "net", m) for m in others},
        no_consent={"net_" + m: results.paired(clean, "net", m) for m in others},
        limits=bounds([j["limits"] for j in jobs]),
    )


def main():
    train, test = orders.panel("train"), orders.panel("test")
    orders.independent(train, test)
    plans = orders.read("order.json")
    jobs, unique, total = [], 0, 0
    for doc in test:
        cases, count, measured = collect(doc, plans[doc["id"]])
        jobs.extend(cases)
        unique += count
        total += measured
    output = summary(jobs)
    output.update(unique=unique, sweep_unique=total, train_limits=bounds([
        attainable(d["base"], j, d["outcomes"][j["material"]]) for d in train for j in orders.JOBS
    ]))
    orders.save("results.json", output)
    risk = {}
    for j in jobs:
        risk[j["id"]] = j["methods"].pop("risk")
        del j["limits"]
    orders.save("risk.json", risk)
    orders.save("selected.json", jobs)
    print([(r["key"], r["full"]) for r in output["summary"]], output["pairs"], output["limits"])


if __name__ == "__main__":
    main()

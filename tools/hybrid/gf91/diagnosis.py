"""Descriptive analysis after the experiment. No effect on ranking or scoring."""

import json
from collections import Counter

import numpy

from tools.hybrid.gf9 import results
from tools.hybrid.gf91 import orders


def classify(base, job, rows):
    """What prevents joint success, or does every solution need consent?"""
    light = finish = valid = consent = False
    for i in orders.allowed(job):
        row = rows[i]
        if not row["ok"]:
            continue
        valid = True
        metrics = results.metrics(base, row, job)
        if metrics["s"] == 100:
            if not row["outside"]:
                return "autonomous"
            consent = True
        light |= metrics["light"] == 100
        finish |= metrics["finish"] == 100
    if consent:
        return "consent_only"
    if not valid:
        return "no_valid"
    if light and finish:
        return "incompatible"
    if light:
        return "finish"
    return "light" if finish else "both"


def call_difference(rows):
    delta = [len(m["net"]["attempts"]) - len(m["fixed"]["attempts"]) for m in rows]
    houses = numpy.array(delta).reshape(-1, len(orders.JOBS)).mean(1)
    rng = numpy.random.default_rng(782)
    samples = rng.choice(houses, size=(10000, len(houses))).mean(1)
    return dict(mean=float(houses.mean()), ci=numpy.percentile(samples, [2.5, 97.5]).tolist())


def analyze(split, limits):
    outcomes, histogram = Counter(), Counter()
    for doc in orders.panel(split):
        source = doc if split == "train" else orders.read(f"sweep/{doc['id']}.json")
        counts = Counter(classify(doc["base"], j, source["outcomes"][j["material"]])
                         for j in orders.JOBS)
        histogram[counts["autonomous"] + counts["consent_only"]] += 1
        outcomes.update(counts)
    if (outcomes.total() != limits["total"] or outcomes["autonomous"] != limits["no_consent"]
            or outcomes["autonomous"] + outcomes["consent_only"] != limits["full"]):
        raise ValueError("Classification differs from measured limits")
    return dict(categories=outcomes, possible_per_house=dict(sorted(histogram.items())))


def main():
    report = orders.read("results.json")
    jobs = orders.read("selected.json")
    plans = orders.read("order.json")
    rows = [j["methods"] for j in jobs]
    first = [dict(methods={k: dict(s=100 * m[k]["first"]) for k in ("net", "fixed")})
             for m in rows]
    lists = [p["methods"] for house in orders.read("test.json") for p in plans[house["id"]]]
    output = dict(
        train=analyze("train", report["train_limits"]),
        test=analyze("test", report["limits"]),
        first_net_fixed=results.paired(first, "net", "fixed"),
        calls_net_fixed=call_difference(rows),
        same_net_top=sum(m["net"] == m["top"] for m in lists),
        local_lists={k: sum(any(a["scope"] >= 2 for a in m[k]) for m in lists)
                     for k in lists[0]},
    )
    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()

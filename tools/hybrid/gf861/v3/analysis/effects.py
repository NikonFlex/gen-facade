"""Exploratory paired outcome changes and calibration on the first unranked cycle."""

import json
from collections import Counter
from statistics import mean

from tools.hybrid.gf861.v3.analysis import summary

PAIRS = (("a", "b"), ("a", "c"), ("b", "full"), ("c", "full"), ("full", "oracle"))


def compare(before, after):
    prev = any(t["full"] for t in before["trials"])
    post = any(t["full"] for t in after["trials"])
    first = len(before["portfolio"]) >= 2
    second = len(after["portfolio"]) >= 2
    return dict(
        gainFull=int(post and not prev),
        lostFull=int(prev and not post),
        gainPair=int(second and not first),
        lostPair=int(first and not second),
    )


def predictions(proposals, task):
    for t in task["trials"]:
        prediction = proposals["init"]["rank"][t["index"]]["y"]
        yield prediction, [t["result"]["ok"], t["eligible"], t["light"], t["privacy"], t["score"]]


def observed(pairs):
    metrics = {}
    for i, k in enumerate(["build", "eligible", "light", "privacy", "score"]):
        values = [(p[i], q[i]) for p, q in pairs if q[i] is not None]
        errors = [x - y for x, y in values]
        metrics[k] = dict(
            count=len(values),
            mae=mean(map(abs, errors)),
            mse=mean(x * x for x in errors),
            observed=mean(y for _, y in values),
            predicted=mean(x for x, _ in values),
        )
    return metrics


def main():
    differences = {f"{b}-{a}": Counter() for a, b in PAIRS}
    rows = []
    for h in summary.read(summary.ROOT / "panel.json")["houses"]:
        raw = summary.read(summary.ROOT / "raw" / (h["id"] + ".json"))
        for brief, record in raw["proposals"].items():
            tasks = {t["method"]: t for t in raw["tasks"] if t["brief"] == brief}
            rows.extend(predictions(record, tasks["a"]))
            for a, b in PAIRS:
                differences[f"{b}-{a}"].update(compare(tasks[a], tasks[b]))
    if len(rows) != 432:
        raise ValueError("Incomplete panel")
    output = dict(versus=differences, calibration=observed(rows))
    (summary.ROOT / "effects.json").write_text(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()

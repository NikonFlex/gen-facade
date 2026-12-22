"""Summarize unique observed edges separately from goal-by-goal decisions."""

import json
from collections import Counter

from tools.hybrid.gf88 import network
from tools.hybrid.gf815 import play, train
from tools.hybrid.gf816 import experiment


def counts(rows):
    errors = [abs(r["truth"] - r["prediction"]) for r in rows]
    return dict(
        n=len(rows),
        exact=errors.count(0),
        template=sum(r["template"] == r["truth"] for r in rows),
        within5=sum(e <= 5 for e in errors),
        mean_cm=sum(errors) / len(rows) if rows else None,
    )


def visual(jobs, rows):
    picks = {(j["id"], j["methods"][train.EDGES]["pick"]) for j in jobs}
    seen = set()
    selected = []
    for r in rows:
        key = (r["id"], r["code"], r["wall"], r["index"], r["field"])
        if key in seen:
            raise ValueError("Duplicate observation")
        seen.add(key)
        if key[:2] in picks:
            selected.append(r)
    return dict(
        all=counts(selected),
        moved=counts([r for r in selected if r["truth"]]),
        walls=len({(r["id"], r["code"], r["wall"]) for r in selected}),
        houses=len({r["id"] for r in selected}),
    )


def compare(jobs, first, second):
    pairs = [(j["methods"][first], j["methods"][second]) for j in jobs]
    delta = [a["s"] - b["s"] for a, b in pairs]
    return dict(
        **play.paired(delta),
        won=sum(a["s"] == 100 > b["s"] for a, b in pairs),
        lost=sum(b["s"] == 100 > a["s"] for a, b in pairs),
        higher=sum(d > 0 for d in delta),
        lower=sum(d < 0 for d in delta),
    )


def main():
    root = experiment.ROOT
    jobs = json.loads((root / "jobs.json").read_text())
    rows = json.loads((root / "sight.json").read_text())
    report = json.loads((root / "results.json").read_text())
    if experiment.summarize(jobs) != report:
        raise ValueError("Report mismatch")
    docs = experiment.read(network.Split.TEST.value, 48)
    total = 0
    for d in docs:
        row = json.loads((root / "audit" / (d["id"] + ".json")).read_text())
        codes = {m["pick"] for j in jobs if j["id"] == d["id"] for m in j["methods"].values()} - {0}
        if row["hash"] != d["base"]["hash"] or set(row["codes"]) != codes:
            raise ValueError("Incomplete audit")
        total += len(codes)
    extra = [a for d in docs for a in d["actions"][d["oldCount"] :]]
    comparisons = [
        (train.EDGES, experiment.OLD),
        (experiment.FROZEN, experiment.OLD),
        (train.EDGES, experiment.FROZEN),
        (experiment.CONTROL, experiment.LEGACY_CONTROL),
        (play.CEILING, experiment.EXHAUSTIVE),
    ]
    summary = dict(
        visual=visual(jobs, rows),
        verified=total,
        old_count=sum(d["oldCount"] for d in docs),
        extra_count=len(extra),
        extra_ok=sum(a["result"]["ok"] for a in extra),
        refused=Counter(a["result"]["reason"] for a in extra if not a["result"]["ok"]),
        differences={a + "-" + b: compare(jobs, a, b) for a, b in comparisons},
    )
    experiment.write(root / "summary.json", summary)


if __name__ == "__main__":
    main()

"""Descriptive decomposition of reachability, without fitting or changing the catalogues."""

from collections import Counter

from tools.hybrid.gf10 import report


def reason(base, job, rows):
    if not rows:
        return "empty"
    valid = [report.results.metrics(base, r, job) for r in rows if r["ok"]]
    if not valid:
        return "refused"
    if any(v["s"] == 100 for v in valid):
        return "full"
    light = any(v["light"] == 100 for v in valid)
    finish = any(v["finish"] == 100 for v in valid)
    if light and finish:
        return "conflict"
    if light:
        return "finish"
    return "light" if finish else "both"


def requires_move(old, successful, other_hit):
    return not other_hit and bool(successful) and old not in successful


def examine(d, job):
    def pattern(i):
        return report.axes(d["options"][i]["fixed"], d["level"])

    rows = {k: [r for _, r in report.choices(d, job, k)] for k in report.GROUPS}
    why = {k: reason(d["base"], job, v) for k, v in rows.items()}
    old = d["axes"]
    winning = [pattern(i) for i, _ in report.available(d, job, "design")]
    other = why["edit"] == "full" or why["axes"] == "full"
    return why, dict(
        combined=other or bool(winning),
        stationary=other or old in winning,
        requires_move=requires_move(old, winning, other),
        design_requires_move=requires_move(old, winning, False),
        only_sizes=why["axes"] == "full" and why["edit"] != "full" and not winning,
        design_gain=bool(winning) and why["edit"] != "full",
        design_loss=not winning and why["edit"] == "full",
    )


def losses(cases):
    return Counter(c["design"] for c in cases if c["edit"] == "full" and c["design"] != "full")


def measure(docs):
    cases = []
    groups = {k: Counter() for k in report.GROUPS}
    totals, houses = Counter(), Counter()
    changes = Counter()
    for d in docs:
        present = set()
        for job in report.JOBS:
            why, flags = examine(d, job)
            cases.append(why)
            for k, value in why.items():
                groups[k][value] += 1
            hit = [k for k, yes in flags.items() if yes]
            totals.update(hit)
            present.update(hit)
        houses.update(present)
        changes.update(stages(d))
    return dict(reasons=groups, jobs=totals, houses=houses, movement=changes, losses=losses(cases))


def stages(d):
    def changed(i):
        return report.axes(d["options"][i]["fixed"], d["level"]) != d["axes"]

    moved = [d["options"][i] for i in d["groups"]["design"] if changed(i)]
    admitted = [o for o in moved if any(r["ok"] for r in o["outcomes"].values())]
    return dict(
        moved_options=len(moved), accepted_options=len(admitted),
        proposed_houses=int(bool(moved)), admitted_houses=int(bool(admitted)),
        extra_options=sum(o.get("extra", False) for o in moved),
    )


if __name__ == "__main__":
    data = {k: measure(report.load(k)) for k in ("train", "main", "repeat")}
    report.store(report.ROOT / "causes.json", data)
    print(data)

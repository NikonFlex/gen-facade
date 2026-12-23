"""Exploratory checks after the first panel. They do not change the main endpoint."""

from collections import Counter
from dataclasses import replace
from statistics import median

from tools.hybrid.gf11 import report


def without_alignment(s, q):
    shape = all(k == "aligned" for k in report.geometry_errors(q))
    return report.passes(replace(s, shape=shape))


def light_privacy(a, b):
    if a.rays == b.rays:
        return False
    exposed, sheltered = (a, b) if a.rays > b.rays else (b, a)
    return max(exposed.living - sheltered.living, exposed.other - sheltered.other) >= 10


def sensitivity(d, group):
    rows = report.entries(d, group)
    valid = [s for s in rows if report.passes(s)]
    quality = {s.index: d["options"][s.index]["result"]["quality"] for s in rows}
    strict = [s for s in valid if s.extra]
    rhythm = [s for s in valid if quality[s.index]["rhythm"][1] > 0]
    return dict(
        no_alignment=report.has_pair(
            [s for s in rows if without_alignment(s, quality[s.index])]
        ),
        rhythm_tested=report.has_pair(rhythm),
        strict_trade=bool(report.trade_pairs(strict)),
        trade_light_privacy=any(light_privacy(a, b) for a, b in report.trade_pairs(valid)),
        normal=report.has_pair(valid),
    )


def transitions(docs):
    counts, living, other, rays = Counter(), [], [], []
    for doc in docs:
        before, after = (doc["groups"][k] for k in ("control", "design"))
        for i, j in zip(before, after, strict=True):
            pair = [doc["options"][k] for k in (i, j)]
            if pair[0]["fixed"] == pair[1]["fixed"]:
                counts["unchanged"] += 1
                continue
            flags = [int(o["result"]["ok"]) for o in pair]
            counts[f"technical_{flags[0]}{flags[1]}"] += 1
            if not all(flags):
                continue
            a, b = report.slot(doc, i), report.slot(doc, j)
            living.append(b.living - a.living)
            other.append(b.other - a.other)
            rays.append(b.rays - a.rays)
    return dict(transitions=counts, living=effect(living), other=effect(other), rays=effect(rays))


def effect(values):
    return dict(
        median=median(values) if values else None,
        positive=sum(v > report.EPS for v in values),
        negative=sum(v < -report.EPS for v in values),
        unchanged=sum(abs(v) <= report.EPS for v in values),
    )


def explain(docs):
    rows = [{k: sensitivity(d, k) for k in ("control", "design")} for d in docs]
    result = {k: {m: sum(r[k][m] for r in rows) for m in rows[0][k]} for k in rows[0]}
    result["gains_already_possible_without_alignment"] = sum(
        r["design"]["normal"] and not r["control"]["normal"] and r["control"]["no_alignment"]
        for r in rows
    )
    return result


if __name__ == "__main__":
    panels = {k: report.load(k) for k in report.SPLITS}
    result = {k: explain(docs) for k, docs in panels.items()}
    result["matched"] = transitions(panels["level_main"] + panels["level_repeat"])
    report.store("diagnostic", result)
    print(result)

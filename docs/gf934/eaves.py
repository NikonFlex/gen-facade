"""Чувствительность F1 к несовпадению области разметки и выхода. Без подбора весов."""

import csv
from collections import defaultdict
from pathlib import Path

from archive import OUT, write_csv
from compare import hits
from dev import load, rows

from lume import contracts

RESULTS = Path(__file__).parent / "results"


def inspect():
    control = {}
    audit = []
    for k, s in rows():
        x = load(k, s)
        eave = x.plan.wings[0].eave_height_m
        excess = [o.sill_m + o.height_m - eave for o in x.windows]
        retained = tuple(o for o, d in zip(x.windows, excess, strict=True) if d <= 1e-7)
        if s == "val":
            control[k] = (x.windows, retained)
        audit.append(
            dict(
                id=k,
                split=s,
                used=int(k not in {"st-48320", "st-53372"}),
                eave=eave,
                windows=len(excess),
                above=len(excess) - len(retained),
                max_excess=max([0, *excess]),
                over_1cm=sum(d > 0.01 for d in excess),
            )
        )
    write_csv("eave-audit.csv", audit)
    return control


def score(control, series, file):
    groups = defaultdict(list)
    with (RESULTS / file).open() as stream:
        for r in csv.DictReader(stream):
            k = r["id"]
            original, inside = control[k]
            arm = r["arm"] if series == "fit" else r["axes"] + "-" + r["method"]
            pred = []
            if r["sheet"] == "1":
                path = OUT / f"{series}-{r['seed']}" / f"{k}-{arm}.json"
                plan = contracts.PlanIR.model_validate_json(path.read_bytes())
                pred = [o for o in plan.openings if not o.is_main_entrance]
            if (len(pred), len(original), hits(pred, original)) != tuple(
                int(r[c]) for c in ("predicted", "reference", "hits")
            ):
                raise ValueError(f"Ошибка повтора {path if pred else k}")
            for scope, refs in (("original", original), ("inside", inside), ("whole", original)):
                if scope == "whole" and len(original) != len(inside):
                    continue
                groups[arm, scope].append((len(pred), len(refs), hits(pred, refs)))
    for (arm, scope), items in groups.items():
        p, t, h = map(sum, zip(*items, strict=True))
        yield dict(
            series=series,
            arm=arm,
            scope=scope,
            runs=len(items),
            predicted=p,
            reference=t,
            hits=h,
            f1=2 * h / (p + t),
        )


if __name__ == "__main__":
    val = inspect()
    write_csv(
        "eave-f1.csv", [*score(val, "fit", "by-house.csv"), *score(val, "v2", "control-v2.csv")]
    )

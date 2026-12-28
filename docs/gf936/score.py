"""Сводка среза стен. Запуск из подготовленного каталога, с docs/gf934 в PYTHONPATH."""

from collections import defaultdict
from statistics import mean

from archive import OUT, write_csv
from compare import hits
from dev import load, rows
from paired_v2 import ARMS, collect, f1, paired
from pattern import best, walls
from train import cases

from lume import contracts, data
from lume.data.study import calibrate
from lume.metrics_core import house_signature
from lume.metrics_core.novelty import _distance


def training_plans():
    real = cases()
    variants = calibrate(x.record(data.Split.TRAIN) for x in real).balanced(2000)
    return [
        x.plan.model_copy(update={"openings": x.plan.openings + x.windows})
        for x in [*real, *variants]
    ]


def verified(records, refs, plans):
    bank = list(map(house_signature, plans))
    candidates = [face for plan in plans for face in walls(plan)]
    seen = set()
    for r in records:
        seed, name = int(r["seed"]), r["id"]
        arm = r["axes"] + "-" + r["method"]
        key = seed, name, arm
        if key in seen or name not in refs or seed not in range(934, 937) or arm not in ARMS:
            raise ValueError(key)
        seen.add(key)
        pred, distance, matches = [], "", []
        if r["sheet"] == "1":
            file = OUT / f"v2-{seed}" / f"{name}-{arm}.json"
            plan = contracts.PlanIR.model_validate_json(file.read_bytes())
            pred = [o for o in plan.openings if not o.is_main_entrance]
            matches = [best(face, candidates) for face in walls(plan)]
            signature = house_signature(plan)
            distance = min(_distance(signature, t) for t in bank)
        counts = len(pred), len(refs[name]), hits(pred, refs[name])
        if counts != tuple(int(r[k]) for k in ("predicted", "reference", "hits")):
            raise ValueError(key)
        yield dict(**r, nearest_train=distance, wall_iou=mean(matches) if matches else "")
    if len(seen) != len(refs) * 3 * len(ARMS):
        raise ValueError("Неполная панель")


def main():
    refs = {k: load(k, s).windows for k, s in rows() if s == "val"}
    bank = training_plans()
    table = list(verified(collect(), refs, bank))
    write_csv("wall-control.csv", table)
    groups = defaultdict(dict)
    for r in table:
        groups[r["axes"] + "-" + r["method"]][r["seed"], r["id"]] = r
    summary = []
    for arm, runs in groups.items():
        valid = [r for r in runs.values() if r["sheet"] == "1"]
        overlaps = [r["wall_iou"] for r in valid if r["wall_iou"] != ""]
        summary.append(
            dict(
                arm=arm,
                attempts=len(runs),
                sheets=len(valid),
                f1=f1(runs.values()),
                train=len(bank),
                wall_iou=mean(overlaps) if overlaps else "",
                nearest=min((r["nearest_train"] for r in valid), default=""),
                rules=mean(float(r["rules"]) for r in valid) if valid else "",
            )
        )
    write_csv("wall-summary.csv", summary)
    pairs = [("knn-mask", "knn-prior"), ("mlp-mask", "mlp-prior"), ("mlp-mask", "knn-mask")]
    write_csv("wall-deltas.csv", [paired(groups, a, b) for a, b in pairs])


if __name__ == "__main__":
    main()

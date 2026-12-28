"""Доли возврата и парная разница микро-F1 по домам, с сохранением повторов."""

import csv
from collections import defaultdict
from hashlib import sha256
from random import Random
from statistics import mean

from archive import OUT, read, write_csv

ARMS = ("knn-prior", "knn-mask", "mlp-prior", "mlp-mask", "mlp-reject")


def collect():
    records = []
    fits = []
    for seed in range(934, 937):
        root = OUT / f"v2-{seed}"
        log = read(root / "fit.json")
        for stage in ("balanced", "real"):
            entry = log[stage]
            if sha256((root / (stage + ".lume")).read_bytes()).hexdigest() != entry["sha256"]:
                raise ValueError(f"Другие веса {seed} {stage}")
            fits.append(
                dict(
                    seed=seed,
                    stage=stage,
                    n=entry["accepted"],
                    initial=entry["losses"][0],
                    final=entry["losses"][-1],
                    sha256=entry["sha256"],
                    failures=entry["failures"],
                )
            )
        with (root / "control.csv").open() as stream:
            records.extend(csv.DictReader(stream))
    write_csv("fit-v2.csv", fits)
    return records


def f1(rows):
    return (
        2
        * sum(int(r["hits"]) for r in rows)
        / sum(int(r["reference"]) + int(r["predicted"]) for r in rows)
    )


def paired(groups, a, b):
    common = sorted(k for k in groups[a] if groups[a][k]["sheet"] == groups[b][k]["sheet"] == "1")
    houses = defaultdict(list)
    for k in common:
        houses[k[1]].append(k)

    def delta(ids):
        keys = [key for i in ids for key in houses[i]]
        return f1([groups[a][k] for k in keys]) - f1([groups[b][k] for k in keys])

    rng = Random(934)  # noqa: S311
    sample = sorted(delta(rng.choices(list(houses), k=len(houses))) for _ in range(10000))
    return dict(
        a=a,
        b=b,
        houses=len(houses),
        shared=len(common),
        difference=delta(houses),
        low=sample[249],
        high=sample[9749],
    )


def main():
    records = collect()
    groups = {a: {} for a in ARMS}
    with (OUT / "by-house.csv").open() as stream:
        expected = {(r["seed"], r["id"]): r["reference"] for r in csv.DictReader(stream)}
    for r in records:
        k = r["seed"], r["id"]
        if r["reference"] != expected[k]:
            raise ValueError("Разные контрольные окна")
        groups[r["axes"] + "-" + r["method"]][k] = r
    if len(records) != 225 or any(d.keys() != expected.keys() for d in groups.values()):
        raise ValueError("Неполная панель")
    write_csv("control-v2.csv", records)
    results = []
    for a, d in groups.items():
        success = [r for r in d.values() if r["sheet"] == "1"]
        results.append(
            dict(
                arm=a,
                returned=len(success),
                passes=sum(int(r["geometry"]) for r in success),
                aligned=sum(int(r["phases"]) for r in success),
                blank=sum(int(r["blank"]) for r in success),
                hits=sum(int(r["hits"]) for r in success),
                n=sum(int(r["predicted"]) for r in success),
                f1=f1(list(d.values())),
                mae=mean(abs(int(r["predicted"]) - int(r["reference"])) for r in success),
                rules=mean(float(r["rules"]) for r in success),
            )
        )
    write_csv("summary-v2.csv", results)
    write_csv(
        "difference-v2.csv",
        [
            paired(groups, "mlp-mask", b)
            for b in ("mlp-prior", "knn-prior", "knn-mask", "mlp-reject")
        ]
        + [paired(groups, "knn-mask", "knn-prior")],
    )


if __name__ == "__main__":
    main()

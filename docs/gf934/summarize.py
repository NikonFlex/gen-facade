"""Итог на единицу «дом». Случайные повторы усредняются внутри дома."""

import csv
import json
from collections import defaultdict
from hashlib import sha256
from random import Random
from statistics import mean, median

from archive import OUT, read, write_csv

ARMS = "rule prior ar one reject guided synthetic real rest".split()


def records():
    losses = []
    rows = []
    for seed in range(934, 937):
        out = OUT / f"fit-{seed}"
        with (out / "compare.csv").open() as stream:
            block = list(csv.DictReader(stream))
        if len(block) != 135 or any(int(r["seed"]) != seed for r in block):
            raise ValueError(f"Не завершено {seed}")
        rows.extend(block)
        stages = read(out / "loss.json")
        rest = read(out / "rest/metrics.json")
        stages["rest"] = [dict(source="portfolio", losses=rest["losses"], sha256=rest["sha256"])]
        for arm, series in stages.items():
            path = out / ("rest/wall.lume" if arm == "rest" else arm + ".lume")
            if sha256(path.read_bytes()).hexdigest() != series[-1]["sha256"]:
                raise ValueError(f"Подменены веса {path}")
            for step in series:
                loss = step["losses"]
                losses.append(
                    dict(
                        seed=seed,
                        arm=arm,
                        source=step["source"],
                        steps=len(loss) - 1,
                        initial=loss[0],
                        final=loss[-1],
                        sha256=step.get("sha256", ""),
                        accepted=rest["iterations"][0]["before"] if arm == "rest" else "",
                    )
                )
    write_csv("losses.csv", losses)
    return rows


def summary(arm, group):
    def total(k):
        return sum(int(r[k]) for r in group)

    def average(k):
        return round(mean(float(r[k]) for r in group if r[k]), 5) if total("sheet") else ""

    return dict(
        arm=arm,
        runs=len(group),
        sheets=total("sheet"),
        bounds=total("bounds"),
        finite=total("finite") if arm != "rule" else "",
        particles=total("particles"),
        hits=total("hits"),
        windows=total("predicted"),
        targets=total("reference"),
        f1=round(2 * total("hits") / (total("reference") + total("predicted")), 5),
        geometry=average("geometry"),
        consistency=average("consistency"),
        brief=average("brief"),
        symmetry=average("symmetry"),
        flux=average("flux"),
        median_seconds=median(float(r["seconds"]) for r in group),
    )


def main():
    rows = records()
    groups = defaultdict(list)
    for r in rows:
        groups[r["arm"]].append(r)
    panel = {(s, k["id"]) for k in rows for s in ("934", "935", "936")}
    if len(panel) != 45 or any({(r["seed"], r["id"]) for r in groups[a]} != panel for a in ARMS):
        raise ValueError("Непарный контроль")
    overview = [summary(a, groups[a]) for a in ARMS]
    write_csv("comparison.csv", overview)
    write_csv("by-house.csv", rows)
    pairs = defaultdict(list)
    ref = {(r["seed"], r["id"]): int(r["sheet"]) for r in groups["reject"]}
    for r in groups["guided"]:
        key = r["id"]
        pairs[key].append(int(r["sheet"]) - ref[r["seed"], key])
    diffs = [mean(seq) for seq in pairs.values()]
    rng = Random(934)  # noqa: S311
    boot = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(10000))
    print(
        json.dumps(
            dict(
                mean=mean(diffs),
                lo=boot[249],
                hi=boot[9749],
                by_house={k: mean(v) for k, v in pairs.items()},
            )
        )
    )


if __name__ == "__main__":
    main()

"""Открытый DEV. Каждая попытка учитывается даже при отказе до выдачи плана."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from random import Random

from lume.bench.panels import reliability
from lume.cad.model import Lighting
from lume.pipeline.showcase import _options, certify


def measure(pair):
    seed, profile = pair
    row = dict(seed=seed, profile=profile, failure=True)
    try:
        solved = certify(seed, _options(profile))
        plan = solved.solution.plan
        points = [(round(w.start.x, 3), round(w.start.y, 3)) for w in plan.walls]
        row["outline"] = sha256(json.dumps(points).encode()).hexdigest()[:16]
        house = solved.project()
        raw = solved.mesh(Lighting.DAY)
        row["rules"] = house.metrics.geometry.valid_ratio
        row["phase"] = house.metrics.consistency.corner_phase_coherent
        row["glb"] = raw[:4] == b"glTF" and len(raw) == int.from_bytes(raw[8:12], "little")
        row["failure"] = not (row["glb"] and row["rules"] == 1 and row["phase"])
    except Exception as exc:
        row["error"] = f"{type(exc).__name__} {exc}"
    return row


def panel(extra):
    rng = Random(937 if extra else 936)  # noqa: S311
    seeds = (
        rng.sample(range(10000000, 20000000), 40)
        if extra
        else rng.sample(range(100000, 10000000), 300)
    )
    return [(s, rng.randint(1, 24)) for s in seeds]


def summarize(records):
    groups = {}
    for pair, row in zip(panel(False) + panel(True), records, strict=True):
        if pair != (row["seed"], row["profile"]):
            raise ValueError(f"Другая сцена {pair}")
        failed = bool(row.get("error")) or not (
            row["glb"] is True and row["rules"] == 1 and row["phase"] is True
        )
        if row["failure"] is not failed:
            raise ValueError(f"Противоречие в исходе {pair}")
        # Авария до получения контура не должна выпасть из знаменателя.
        key = row["outline"] if "outline" in row else f"error-{pair[0]}"
        if "outline" not in row and not row.get("error"):
            raise ValueError(f"Нет контура {pair}")
        groups[key] = groups.get(key, False) or failed
    return reliability(groups.items())


if __name__ == "__main__":
    if "--check" in sys.argv:
        print(summarize(map(json.loads, sys.stdin)))
    else:
        with ProcessPoolExecutor(3) as pool:
            for record in pool.map(measure, panel("--reserve" in sys.argv)):
                print(json.dumps(record, ensure_ascii=False), flush=True)

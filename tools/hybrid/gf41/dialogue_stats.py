"""Парная повторная выборка по диалогам целиком."""
import json
from pathlib import Path

import numpy as np

OUT = Path("outputs/night")


def paired(a, b):
    delta = np.array([sum(int(r["exact"])-int(s["exact"]) for r, s in zip(x, y, strict=True))
                      for x, y in zip(a, b, strict=True)])
    rng = np.random.default_rng(411000)
    n = len(delta)
    draws = rng.choice(delta, size=(10000, n)).sum(axis=1)
    return dict(steps=int(delta.sum()), interval=np.quantile(draws, [.025, .975]).tolist(),
                wins=int(sum(delta > 0)), losses=int(sum(delta < 0)), ties=int(sum(delta == 0)))


def analyze(data):
    report = {}
    for arm, ds in data.items():
        rows = sum(ds, [])
        report[arm] = dict(
            steps=sum(r["exact"] for r in rows),
            turns=[sum(r["exact"] for r in part) for part in zip(*ds, strict=True)],
            correct_dialogues=sum(all(r["exact"] for r in d) for d in ds),
            final=sum(d[-1]["exact"] for d in ds),
            drift=sum(not r["exact"] and r["local"] for r in rows),
            by_goal={k: [sum(r["status"] == r["expected"] == k for r in rows),
                         sum(r["expected"] == k for r in rows)] for k in ("ask", "refuse")},
            false_stop=sum(r["status"] in ("ask", "refuse") and r["expected"] == "ok"
                           for r in rows),
            vs_rule=paired(ds, data["rule"]), vs_greedy=paired(ds, data["greedy"]))
    return report


if __name__ == "__main__":
    for name in ("replay", "challenge"):
        path = OUT/f"{name}.json"
        data = json.loads(path.read_text())
        stats = analyze(data)
        (OUT/f"{name}-stats.json").write_text(json.dumps(stats))
        for k, r in stats.items():
            print(name, k, r["steps"], r["turns"], r["correct_dialogues"], r["vs_rule"])

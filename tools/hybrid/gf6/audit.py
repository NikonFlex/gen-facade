"""Cross-check logged trials against the frozen input, controls and room limits."""

import argparse
import hashlib
from collections import Counter
from pathlib import Path

from . import experiment, report
from .pilot import OUT, STEPS, Engine, atomic, read


def validate_result(base, candidate):
    if (
        base["lux"].keys() != candidate["lux"].keys()
        or base["rays"].keys() != candidate["rays"].keys()
    ):
        raise ValueError("Room set changed")
    if any(candidate["lux"][k] + 1e-6 < 0.95 * v for k, v in base["lux"].items()):
        raise ValueError("Room light loss")
    if any(candidate["rays"][k] > v for k, v in base["rays"].items()):
        raise ValueError("More exposed bedroom")
    if candidate["light"] < base["light"] - 1e-8 or candidate["privateRays"] > base["privateRays"]:
        raise ValueError("Global protection failure")
    if candidate["outlets"] < base["outlets"] or set(base["applied"]) - set(candidate["applied"]):
        raise ValueError("Lost details")
    if any(b > a for a, b in zip(base["checks"], candidate["checks"], strict=True)):
        raise ValueError("Geometry deterioration")
    if (base["axes"] is None) != (candidate["axes"] is None):
        raise ValueError("Axis availability changed")
    if base["axes"] is not None and candidate["axes"] < base["axes"] - 1e-8:
        raise ValueError("Axis loss")


def without(d, *keys):
    return {k: v for k, v in d.items() if k not in keys}


def validate_scene(before, after):
    if without(before, "input") != without(after, "input"):
        raise ValueError("Project changed")
    b, n = before["input"], after["input"]
    if without(b, "fixed") != without(n, "fixed"):
        raise ValueError("Non-opening fields changed")
    for wall, other in zip(b["fixed"], n["fixed"], strict=True):
        for op, edited in zip(wall, other, strict=True):
            if op["kind"] != "window" and edited != op:
                raise ValueError("Door edited")
            if without(op, "width", "u") != without(edited, "width", "u"):
                raise ValueError("Unexpected opening fields")


def house_audit(home, engine):
    runs, data = report.validate(home)
    base = data["base"]
    sha = hashlib.sha256()
    for name in ("card", "plan", "project", "audit", "observed"):
        sha.update((Path(home["dir"]) / (name + ".json")).read_bytes())
    if sha.hexdigest() != home["sha256"]:
        raise ValueError("Input changed")
    if data["runs"]["agent"][0]["logits"] != data["runs"]["blind"][0]["logits"]:
        raise ValueError("Different initial predictions")
    paths, failures = inspect_attempts(runs, base)
    if len(paths) != data["calls"] or len(data["inference"]) != 2 * STEPS - 1:
        raise ValueError("Unexpected number of engine or Qwen calls")
    if engine:
        original = engine.query(home, [])
        if without(original, "seconds") != without(base, "seconds"):
            raise ValueError(f"Different initial scene {home['id']}")
        for path, expected in paths.items():
            reply = engine.query(home, list(path))
            if any(reply.get(k) != v for k, v in expected.items()):
                raise ValueError(f"Different engine replay {home['id']} {path}")
    return failures


def inspect_attempts(runs, base):
    paths = {}
    failures = Counter()
    for run in runs.values():
        path = []
        for s in run.history:
            trial = path + [s["action"]]
            res = {k: s.get(k) for k in ("ok", "reason", "result")}
            if s["accepted"]:
                res.update(project=s["project"], menu=s["menu"])
            expected = paths.setdefault(tuple(trial), res)
            if expected != res:
                raise ValueError("Different outcomes for identical sequence")
            if s["ok"]:
                validate_result(base["result"], s["result"])
            else:
                failures[s["reason"]] += 1
            if s["accepted"]:
                validate_scene(base["project"], s["project"])
                path = trial
    return paths, failures


def panel(count, engine=None):
    experiment.verify()
    homes = read(OUT / "index.json")["test"][:count]
    total = Counter()
    for h in homes:
        total.update(house_audit(h, engine))
    print("Validated", len(homes), "houses, refusals", total.total())
    atomic(OUT / f"reasons-{count}.json", total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, choices=[12, 48], default=48)
    parser.add_argument("--repeat-engine", action="store_true")
    args = parser.parse_args()
    if args.repeat_engine:
        with Engine() as instance:
            panel(args.count, instance)
    else:
        panel(args.count)

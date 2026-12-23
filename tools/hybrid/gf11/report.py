"""Absolute assessment of frozen layouts. Each row for inference is one plan."""

import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy

from genfacade.schema import OpeningKind

ROOT = Path("outputs/gf11")
SPLITS = ("main", "repeat", "level_main", "level_repeat")
LIMITS = {"normal": (150, 100), "dim": (100, 75), "bright": (200, 150)}
CUTS = ("dim", "bright", "no_light", "no_privacy", "no_shape", "strict", "private")
USES = ("living", "kitchen", "bedroom")
EPS = 1e-7
MIN_DISTANCE = .30


@dataclass
class Slot:
    tag: str
    locations: dict
    windows: int
    living: float
    other: float
    rays: int
    shape: bool
    extra: bool
    index: int = -1

    def utility(self):
        return self.living, self.other, -self.rays


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text())


def store(name, value):
    (ROOT / (name + ".json")).write_text(json.dumps(value, ensure_ascii=False, allow_nan=False))


def locations(doc, fixed):
    level = doc["scene"]["input"]["level"]
    zones = doc["scene"]["plan"]["zones"]
    groups = defaultdict(list)
    for w, row in enumerate(fixed):
        for o in row:
            if o["kind"] != OpeningKind.WINDOW.value:
                continue
            u, half = o["u"], o["width"] / 2
            floor = 1 + math.floor(o["b"] / level)
            z, = [r for r in zones if r["wall"] == w and r["floor"] == floor
                  and u - half >= r["from"] - EPS and u + half <= r["to"] + EPS]
            if z["use"] in USES:
                groups[(w, floor, z["id"])].append(u)
    return {k: sorted(v) for k, v in groups.items()}


def geometry_errors(q):
    failed = ["failRate"] if q["failRate"] > .10 else []
    return failed + [k for k in ("rhythm", "aligned") if 4 * q[k][0] < 3 * q[k][1]]


def shape(q):
    return not geometry_errors(q)


def slot(doc, i):
    o = doc["options"][i]
    r = o["result"]
    rooms = [z for f in doc["scene"]["plan"]["floors"] for z in f["rooms"]]
    if set(r["lux"]) != {z["id"] for z in rooms if z["use"] in USES}:
        raise ValueError("Light coverage")
    if set(r["rays"]) != {z["id"] for z in rooms if z["use"] == "bedroom"}:
        raise ValueError("Bedroom coverage")
    if not all(math.isfinite(x) and x >= 0 for x in r["lux"].values()):
        raise ValueError("Invalid illuminance")
    if not all(x in range(22) for x in r["rays"].values()):
        raise ValueError("Invalid observer count")
    q = r["quality"]
    extra = r["heads"] is not False and r["glazing"] is not False and r["covered"]
    extra = extra and (q["mirror"] is None or q["mirror"] >= .50)
    return Slot(
        tag=o["tag"], locations=locations(doc, o["fixed"]), windows=r["windows"],
        living=min(r["lux"][z["id"]] for z in rooms if z["use"] == "living"),
        other=min(r["lux"][z["id"]] for z in rooms if z["use"] in USES[1:]),
        rays=max(r["rays"].values(), default=0), shape=shape(q), extra=extra, index=i,
    )


def criteria(s, mode="normal"):
    living, other = LIMITS.get(mode, LIMITS["normal"])
    return dict(
        light=mode == "no_light" or (s.living >= living and s.other >= other),
        privacy=mode == "no_privacy" or s.rays <= (0 if mode == "private" else 5),
        shape=mode == "no_shape" or s.shape,
        extra=mode != "strict" or s.extra,
    )


def passes(s, mode="normal"):
    return all(criteria(s, mode).values())


def distance(a, b):
    # A change in count for a room on a wall cannot be paired centre by centre.
    for k in sorted(a.locations.keys() | b.locations.keys()):
        if len(a.locations.get(k, [])) != len(b.locations.get(k, [])):
            return math.inf, k[0]
    return max(((abs(x - y), k[0]) for k in a.locations
                for x, y in zip(a.locations[k], b.locations[k], strict=True)), default=(0., 0))


def different(a, b, delta=MIN_DISTANCE):
    return distance(a, b)[0] >= delta - EPS


def better(a, b, lights=0):
    return any(x > y and x - y >= t for x, y, t in
               zip(a.utility(), b.utility(), (lights, lights, 1), strict=True))


def frontier(rows):
    return [s for s in rows if not any(better(t, s) and not better(s, t) for t in rows)]


def trade_pairs(rows):
    return [(a, b) for a, b in combinations(frontier(rows), 2)
            if different(a, b) and better(a, b, 10) and better(b, a, 10)]


def has_pair(rows):
    return any(different(a, b) for a, b in combinations(rows, 2))


def stats(rows):
    valid = [s for s in rows if passes(s)]
    pairs = [(a, b) for a, b in combinations(valid, 2) if different(a, b)]
    result = dict(
        measured=len(rows), valid=len(valid), any=bool(valid), pair=bool(pairs),
        trade=bool(trade_pairs(valid)), far=any(different(a, b, .60) for a, b in pairs),
        count=any(a.windows != b.windows for a, b in pairs),
        room_count=any(math.isinf(distance(a, b)[0]) for a, b in pairs),
        technical=has_pair(rows), technical_any=bool(rows),
        shape_any=any(s.shape for s in rows), light_any=any(criteria(s)["light"] for s in rows),
        privacy_any=any(criteria(s)["privacy"] for s in rows),
    )
    for mode in CUTS:
        result[mode] = has_pair([s for s in rows if passes(s, mode)])
    return result


def entries(doc, group):
    indices = doc["groups"][group]
    if len(set(indices)) != len(indices) or len(indices) > 12:
        raise ValueError("Repeated choice or over budget")
    return [slot(doc, i) for i in indices if doc["options"][i]["result"]["ok"]]


def totals(doc, group):
    rows = entries(doc, group)
    summary = stats(rows)
    summary["offered"] = len(doc["groups"][group])
    if group == "design":
        valid = [s for s in rows if passes(s)]
        summary["seeds"] = has_pair([s for s in valid if s.tag == "seed"])
        summary["no_shift"] = has_pair([s for s in valid if s.tag != "shift"])
        summary["new_vs_base"] = any(
            different(s, b) for b in entries(doc, "base") for s in valid
        )
        summary["undefined_rhythm"] = sum(
            doc["options"][s.index]["result"]["quality"]["rhythm"][1] == 0 for s in valid
        )
        summary["undefined_aligned"] = sum(
            doc["options"][s.index]["result"]["quality"]["aligned"][1] == 0 for s in valid
        )
    return summary


def wilson(hits, n):
    z = 1.959963984540054
    p = hits / n
    center = p + z**2 / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    return [100 * x / (1 + z**2 / n) for x in (center - margin, center + margin)]


def compare(rows):
    diff = [int(x["design"]["pair"]) - int(x["control"]["pair"]) for x in rows]
    rng = numpy.random.default_rng(782)
    samples = rng.choice(diff, size=(10000, len(rows))).mean(1)
    return dict(
        pp=100 * sum(diff) / len(diff), wins=diff.count(1), losses=diff.count(-1),
        ci=numpy.percentile(100 * samples, [2.5, 97.5]).tolist(),
    )


def detail(docs):
    errors, counted = Counter(), Counter()
    for doc in docs:
        for i in doc["groups"]["design"]:
            o = doc["options"][i]
            r = o["result"]
            tag = o["tag"]
            counted[tag + "_offered"] += 1
            if not r["ok"]:
                errors[r["reason"].split(":")[0]] += 1
                continue
            s = slot(doc, i)
            failures = geometry_errors(r["quality"])
            counted["fail_aligned"] += int("aligned" in failures)
            counted["shape_only_aligned"] += int(failures == ["aligned"])
            counted[tag + "_measured"] += 1
            counted[tag + "_valid"] += int(passes(s))
            for key, passed in criteria(s).items():
                counted["fail_" + key] += int(not passed)
    return dict(by_action=dict(counted), technical_errors=dict(errors.most_common()))


def ready(n, pairs, trades):
    return pairs * 3 >= n and trades * 6 >= n


def summarize(docs):
    rows = [{k: totals(d, k) for k in ("control", "design", "base")} for d in docs]
    out = detail(docs)
    for k in rows[0]:
        out[k] = {m: sum(r[k][m] for r in rows) for m in rows[0][k]}
        out[k]["pair_ci"] = wilson(out[k]["pair"], len(docs))
    out["delta"] = compare(rows)
    out["n"] = len(docs)
    out["ready"] = ready(len(docs), out["design"]["pair"], out["design"]["trade"])
    out["ids"] = {d["id"]: r for d, r in zip(docs, rows, strict=True)}
    return out


def load(split):
    level = split.startswith("level_")
    panel = read("reserve" if level else "panel")[split]
    docs = [read(split + "/" + p["id"]) for p in panel]
    expected = 24 if level else 48
    if len(panel) != expected or any(d[k] != v for p, d in zip(panel, docs, strict=True)
                               for k, v in p.items()):
        raise ValueError("Wrong panel")
    return docs


if __name__ == "__main__":
    data = {k: summarize(load(k)) for k in SPLITS}
    paired = [r for s in SPLITS[2:] for r in data[s]["ids"].values()]
    store("pooled", compare(paired))
    store("results", data)
    for key, row in data.items():
        print(key, row["design"], row["delta"], "ready", row["ready"])

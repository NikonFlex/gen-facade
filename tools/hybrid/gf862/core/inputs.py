"""Plan-only inputs. Decode documents only after split metadata permits it."""

import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy

from genfacade.schema import OpeningKind, Split
from tools.hybrid.fresh.arch37 import split
from tools.hybrid.gf861.freeze import keys, ring

DATA = Path("/root/dev/gen-facade/data")
ROOT = Path("outputs/gf862")
FILES = ROOT / "data"
PERSON = ("living", "bedroom", "kitchen")
TRAIN = Split.TRAIN.value
VAL = Split.VAL.value


def read_allowed(p, part):
    if part not in (TRAIN, VAL):
        raise ValueError("Unauthorized split")
    with p.open("rb") as f:
        m = re.search(rb'"split"\s*:\s*"(\w+)"', f.read(256))
        if not m:
            raise ValueError(f"No split header {p}")
        if m[1].decode() != part:
            return None
        f.seek(0)
        data = json.load(f)
    if data["split"] != part:
        raise ValueError("Split mismatch")
    return data


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def store(p, data):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    tmp.replace(p)


def collision(k, refs):
    return any(any(k[name] == a[name] for name in k) for a in refs)


def barriers(lo, hi, blocks):
    for left, right in sorted(blocks):
        if left > lo:
            yield lo, min(hi, left)
        lo = max(lo, right)
        if lo >= hi:
            return
    if hi > lo:
        yield lo, hi


def side_segments(side, floor):
    spans = [(f["x0_m"], f["x1_m"]) for f in side["forbidden"]]
    if not floor:
        spans.extend(
            (e["x_m"], e["x_m"] + e["width_m"])
            for e in side["openings"]
            if e["external"] and e["kind"] != OpeningKind.WINDOW
        )
    return [
        dict(lo=left, hi=r, f=floor, room="", use="unknown", area=0)
        for left, r in barriers(0, side["length_m"], spans)
    ]


def local(d, source):
    sides = d["plan"]["sides"]
    floors = min(2, d.get("sheet", {}).get("spec", {}).get("floors", 1))
    walls = []
    for s in sides:
        spans = [a for f in range(floors) for a in side_segments(s, f)]
        doors = [
            [o["x_m"], o["width_m"]]
            for o in s["openings"]
            if o["external"] and o["kind"] != OpeningKind.WINDOW
        ]
        walls.append(
            dict(
                length=s["length_m"],
                normal=s["orientation"],
                doors=doors,
                neighbours=[],
                spans=spans,
            )
        )
    return dict(
        id=str(d["id"]),
        form=source,
        ring=d["plan"]["outline"],
        floors=floors,
        rooms=[],
        walls=walls,
        source=source,
    )


def neighbours(d, start, normal, length):
    nx, ny = normal
    ns = []
    for n in d["neighbours"]:
        xl, yl, xh, yh = n["bounds"]
        xy = [(x - start[0], y - start[1]) for x in (xl, xh) for y in (yl, yh)]
        u = [x * (-ny) + y * nx for x, y in xy]
        dist = min(x * nx + y * ny for x, y in xy)
        a, b = max(0, min(u)), min(length, max(u))
        if b > a and dist > 0:
            ns.append(dict(id=n["id"], height=n["top"], distance=dist, start=a, end=b))
    return ns


def fresh_spans(d, i, doors):
    spans = []
    for z in d["zones"]:
        if z["wall"] != i:
            continue
        blocks = [(x, x + w) for x, w in doors] if z["floor"] == 1 else []
        for left, r in barriers(z["from"], z["to"], blocks):
            spans.append(
                dict(
                    lo=left, hi=r, f=z["floor"] - 1, room=z["id"], use=z["use"], area=z["floorArea"]
                )
            )
    return sorted(spans, key=lambda a: (a["f"], a["lo"]))


def fresh(d):
    walls = []
    for i, (x, y) in enumerate(d["ring"]):
        u, v = d["ring"][(i + 1) % len(d["ring"])]
        length = math.hypot(u - x, v - y)
        normal = [(v - y) / length, (x - u) / length]
        doors = [[o["u"] - o["width"] / 2, o["width"]] for o in d["doors"][i]]
        walls.append(
            dict(
                length=length,
                normal=normal,
                doors=doors,
                neighbours=neighbours(d, (x, y), normal, length),
                spans=fresh_spans(d, i, doors),
            )
        )
    rooms = sorted({z["id"] for z in d["zones"] if z["use"] in PERSON})
    return dict(
        id=d["id"],
        form=d["form"],
        floors=d["floors"],
        ring=d["ring"],
        walls=walls,
        rooms=rooms,
        source="fresh",
        seed=d["seed"],
        cell=d["cell"],
        site=d["neighbours"],
    )


def records(source, part):
    for p in sorted((DATA / source).glob("*.json")):
        if p.name.startswith("_"):
            continue
        d = read_allowed(p, part)
        if d:
            yield d, p


def identify(plan):
    return dict(id=plan["id"], **keys(plan["ring"]))


def heldout(candidates):
    seen = set()
    out = []
    counts = Counter()
    for plan in candidates:
        cell = plan.get("cell", -1)
        if counts[cell] >= (48 if cell < 0 else 4):
            continue
        k = identify(plan)
        if not seen.isdisjoint([k["plan"], k["shape"], k["id"]]):
            continue
        out.append(plan)
        counts[cell] += 1
        seen.update([k["plan"], k["shape"], k["id"]])
    if len(out) != 96:
        raise ValueError(counts)
    return out


def distances(hold):
    by_size = defaultdict(list)
    for h in hold:
        by_size[len(h["ring"])].extend(split._orders(ring(h["ring"])))
    return {k: numpy.array(v) for k, v in by_size.items()}


def closest(points, refs):
    if len(points) not in refs:
        return None
    target = numpy.array(split._normalize(ring(points)))
    return float(numpy.abs(refs[len(points)] - target).max(axis=(1, 2)).min())


def original(d, p, source):
    plan = local(d, source)
    plan.update(path=str(p.relative_to(DATA)), sha256=digest(p), split=d["split"])
    return plan


def candidates(raw):
    for d in raw:
        if "ring" in d and d["seed"] < 9620000:
            yield fresh(d)
    for source in ["samples/manual", "samples/synthetic", "resplan/houses"]:
        for d, p in records(source, TRAIN):
            yield original(d, p, source)


def select(raw, hold):
    counts = Counter()
    rejected = Counter()
    refs = distances(hold)
    seen = [identify(h) for h in hold]
    pool = []
    cap = {"fresh": 600, "samples/manual": 67, "samples/synthetic": 256, "resplan/houses": 96}
    for plan in candidates(raw):
        s = plan["source"]
        if counts[s] >= cap[s]:
            continue
        match = collision(identify(plan), seen)
        distance = closest(plan["ring"], refs)
        if match or (distance is not None and distance <= 0.05 + 1e-12):
            rejected[s] += 1
            continue
        plan["nearest"] = distance
        counts[s] += 1
        pool.append(plan)
    return pool, counts, rejected


def main():
    raw = list(map(json.loads, (FILES / "plans.jsonl").read_text().splitlines()))
    fresh_exam = [fresh(d) for d in raw if "ring" in d and d["seed"] >= 9620000]
    res = [original(d, p, "resplan/houses") for d, p in records("resplan/houses", VAL)]
    hold = heldout(fresh_exam + res)
    pool, counts, rejected = select(raw, hold)
    partitions = dict(
        exam=hold[:48],
        resval=hold[48:],
        base=[h for h in pool if h["source"] != "resplan/houses"],
        adapt=[h for h in pool if h["source"] == "resplan/houses"],
    )
    hashes = {}
    for name, batch in partitions.items():
        path = FILES / (name + ".json")
        store(path, batch)
        hashes[name] = digest(path)
        print(name, len(batch), Counter(h["form"] for h in batch))
    store(
        FILES / "split.json",
        dict(
            counts=counts,
            rejected=rejected,
            sha256=hashes,
            panels={k: [identify(h) for h in v] for k, v in partitions.items()},
        ),
    )


if __name__ == "__main__":
    main()

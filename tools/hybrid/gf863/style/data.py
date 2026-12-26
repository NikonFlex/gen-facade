"""Paired graph observations. The facade view never sees room labels or generation IDs."""

import json
import math
from collections import Counter
from pathlib import Path

from tools.hybrid.gf862.core import drawing, inputs, targets, verifier

OUT = Path("outputs/gf863/style")
BASE = inputs.FILES
FORMS = ("bar", "compact", "wing", "t", "bay", "annex")
MODES = ("all", "blind", "counts", "length")
USES = (*drawing.PERSON, targets.BATH)
FRESH = "fresh"


def load(name):
    path = BASE / f"{name}.json"
    hashes = json.loads((BASE / "split.json").read_text())["sha256"]
    if inputs.digest(path) != hashes[name]:
        raise ValueError(name)
    return [p for p in json.loads(path.read_text()) if p["source"] == FRESH]


def moments(values):
    mean = sum(values) / max(1, len(values))
    return [mean, math.sqrt(sum((a - mean) ** 2 for a in values) / max(1, len(values)))]


def glass(walls):
    area = sum(verifier._window_area(e) for w in walls for e in w["windows"])
    return area / sum(w["length"] * w["floors"] * 3 for w in walls)


def count_side(w):
    a = w["windows"]
    return [
        len(a) / 5,
        sum(e["floor"] == 0 for e in a) / max(1, len(a)),
        *[sum(e["shape"] == s for e in a) / max(1, len(a)) for s in drawing.SHAPES],
    ]


def style_side(w):
    a = w["windows"]
    x = [(e["x"] + e["w"] / 2) / w["length"] for e in a]
    h = [(e["y"] + e["h"]) / 3 - e["floor"] for e in a]
    return [
        *count_side(w),
        w["length"] / 12,
        glass([w]),
        *moments(x),
        *moments(h),
        *moments([e["w"] / 2 for e in a]),
        *moments([e["h"] / 2 for e in a]),
    ]


def sizes(walls):
    return [a["length"] for a in walls]


def observations(p, ws):
    lengths = sizes(ws)
    return dict(
        id=p["id"],
        style=[style_side(w) for w in ws],
        glass=glass(ws),
        form=FORMS.index(p["form"]),
        corners=(len(ws) - 4) // 2,
        dimensions=[sum(lengths), *lengths, *([0.0] * (8 - len(ws)))],
    )


def views(p, ws, mode):
    plan, facade = [], []
    per = sum(sizes(ws))
    for w, f in zip(p["walls"], ws, strict=True):
        lengths = [w["length"] / 12, per / 45] if mode in (MODES[0], MODES[3]) else [0.0, 0.0]
        spans = w["spans"]
        funcs = [sum(s["use"] == k for s in spans) / max(len(spans), 1) for k in USES]
        pa = [p["floors"] / 2, float(bool(w["doors"])), len(spans) / 4, *funcs]
        fa = count_side(f)
        if mode == MODES[2]:
            pa[-len(USES) :] = [0.0] * len(USES)
        if mode == MODES[3]:
            pa, fa = [0.0] * len(pa), [0.0] * len(fa)
        plan.append([*lengths, *pa])
        facade.append([*lengths, *fa])
    return plan, facade


def records(plans):
    rows = []
    for p in plans:
        for i in range(8):
            tokens = targets.teacher(p, i, False)
            walls = drawing.decode(p, tokens, "multi")
            rows.append(dict(observations(p, walls), label=i, tokens=tokens, plan=p, walls=walls))
    return rows


def manual_wall(f, floors):
    windows = []
    for e in f["elements"]:
        if e["cls"] != targets.WINDOW:
            continue
        shape = (e.get("variant") or {}).get("kind", "rect")
        shape = {"oval": "round", "arch": "arch", "slope": "slope"}.get(shape, "rect")
        windows.append(
            dict(
                x=e["x_m"],
                y=e["y_m"],
                w=e["w_m"],
                h=e["h_m"],
                floor=(e.get("floor") or 1) - 1,
                shape=shape,
            )
        )
    return dict(length=f["side"]["length_m"], floors=floors, windows=windows)


def references(train):
    near = inputs.distances(train)
    keys = list(map(inputs.identify, train))
    refs = []
    for raw, path in inputs.records("samples/manual", inputs.TRAIN):
        p = inputs.local(raw, "manual")
        dist = inputs.closest(p["ring"], near)
        if inputs.collision(inputs.identify(p), keys) or (dist is not None and dist <= 0.05):
            continue
        sheet = raw["sheet"]
        facades = sorted(sheet["facades"], key=lambda w: w["side"]["index"])
        walls = [manual_wall(a, sheet["spec"]["floors"]) for a in facades]
        refs.append(
            dict(
                id=p["id"],
                walls=walls,
                ring=p["ring"],
                nearest=dist,
                path=str(path.relative_to(inputs.DATA)),
                sha256=inputs.digest(path),
            )
        )
    return refs


def assign(refs, exam):
    counts = Counter()
    for p in exam:
        choices = [i for i, r in enumerate(refs) if len(r["walls"]) != len(p["walls"])]
        n = min(choices, key=lambda i: (counts[i], i))
        counts[n] += 1
        yield n, choices[(choices.index(n) + 1) % len(choices)]

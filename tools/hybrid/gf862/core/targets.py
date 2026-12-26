"""Offline-only synthesis and projection of train sheets. Never imported during sampling."""

import math
from collections import Counter, defaultdict

from . import drawing, inputs


def clean(t, box):
    return [v if a else -1 for v, a in zip(t, drawing.active(t, box), strict=True)]


WIDE_ROOMS = ("living", "kitchen")
BATH = "bath"
WINDOW = "window"


def design(s, niche):
    size = s["hi"] - s["lo"]
    if size < 0.899999 or (s["use"] not in drawing.PERSON and size < 1.6):
        return 0
    if niche == 2 and size >= 2.7 and s["use"] in WIDE_ROOMS:
        return 3
    if size >= (5.6, 3.3, 6, 6, 5.5, 6, 6, 4)[niche]:
        return 2
    return 1


def synthetic(w, s, niche):
    """Produce canonical grid labels from plan attributes, without calling Studio."""
    n = design(s, niche)
    size = s["hi"] - s["lo"]
    angle = drawing.context(w, s["lo"], s["hi"])[0]
    maxw = math.floor((size - (0.5 if n == 2 else 0.3)) * 10 / (2 if n == 2 else 1) + 1e-6)
    width = (14, 11, 18, 13, 16, 15, 12, 10)[niche] + int(angle > 0.4)
    width = max(6, min(width, maxw))
    if n == 2:
        width = min(width, 12)
    shape = {3: 1, 4: 2, 5: 3}.get(niche, 0)
    if shape == 1 and width < 11:
        shape = 0
    h = (14, 14, 18, 13, 18, 16, 14, 20)[niche]
    x = 1 if n == 2 else (6 if niche == 6 else 10)
    r = 2 if s["use"] != BATH else 4
    return [n, int(n == 2), x, 20 - x, width - 6, width - 6, h - 9, h - 9, shape, shape, r, r]


def translate(t, head, box):
    if box:
        for i in range(2):
            height = t[4 + i] + 6 if t[8 + i] == 1 else t[6 + i] + 9
            t[10 + i] = min(20, max(0, round(head + 21 + (t[10 + i] - 2) / 2 - height)))
    return clean(t, box)


def teacher(p, niche, box):
    head = (3, 2, 4, 3, 5, 4, 2, 4)[niche]
    header = [head, head, (4, 2, 6, 4, 8, 6, 2, 5)[niche], niche % 6] + [-1] * 8
    return [
        header if not s else translate(synthetic(w, s, niche), head, box)
        for _, w, s in drawing.rows(p)
    ]


def buckets(p, stats):
    path = inputs.DATA / p["path"]
    raw = inputs.read_allowed(path, inputs.TRAIN)
    if raw is None or inputs.digest(path) != p["sha256"]:
        raise ValueError(p["id"])
    found = defaultdict(list)
    for facade in raw["sheet"]["facades"]:
        i = facade["side"]["index"]
        for e in facade["elements"]:
            if e["cls"] != WINDOW:
                continue
            stats["windows"] += 1
            floor = (e.get("floor") or 1) - 1
            center = e["x_m"] + e["w_m"] / 2
            for j, s in enumerate(p["walls"][i]["spans"]):
                if (
                    s["f"] == floor
                    and s["lo"] <= center <= s["hi"]
                    and s["hi"] - s["lo"] >= 0.899999
                ):
                    found[i, j].append(e)
                    break
    return found, raw["sheet"]["spec"]


def project(t, s, items, base):
    size = s["hi"] - s["lo"]
    t[0] = min(2 if size >= 1.7 else 1, len(items))
    selected = sorted(items, key=lambda a: -a["w_m"])[: t[0]]
    for j, e in enumerate(sorted(selected, key=lambda a: a["x_m"])):
        width = max(6, min(22, round(e["w_m"] * 10), math.floor(size * 10 - 3 + 1e-6)))
        reach = size - 0.3 - width / 10
        x = (e["x_m"] + e["w_m"] / 2 - s["lo"] - 0.15 - width / 20) / reach if reach > 1e-6 else 0.5
        t[2 + j] = min(20, max(0, round(x * 20)))
        t[4 + j] = width - 6
        t[6 + j] = min(12, max(0, round(10 * e["h_m"]) - 9))
        t[8 + j] = {"oval": 1, "arch": 2, "slope": 3}.get((e.get("variant") or {}).get("kind"), 0)
        t[10 + j] = min(4, max(0, 2 + round((e["y_m"] + e["h_m"] - base - 2.4) * 20)))
    return t


def local(p, box, stats):
    found, spec = buckets(p, stats)
    out = [[3, 3, 4, 2] + [-1] * 8 for _ in p["walls"]]
    for i, w in enumerate(p["walls"]):
        for j, s in enumerate(w["spans"]):
            base = spec["plinth_m"] + sum(spec["floor_heights_m"][: s["f"]])
            t = project([0] * 12, s, found[i, j], base)
            stats["projected"] += t[0]
            out.append(translate(t, 3, box))
    return out


def corpus(plans, box):
    data = []
    stats = defaultdict(Counter)
    for p in plans:
        if p["source"] == "fresh":
            data.extend((p, i, teacher(p, i, box)) for i in range(8))
        else:
            data.append((p, 0, local(p, box, stats[p["source"]])))
    return data, dict(stats)

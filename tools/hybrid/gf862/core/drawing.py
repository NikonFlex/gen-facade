"""One header per wall followed by addressable interval records. No learned target here."""

import math

BOX = "box"
SHAPES = ("rect", "round", "arch", "slope")
PITCH = (40, 60, 80, 100, 120, 150)
PERSON = ("living", "bedroom", "kitchen")
DIRECTIONS = ("balanced", "paired", "wide", "round", "arched", "slope", "offset", "tall")
MASK = -2
OFF = -1
FIELDS = 12
VOCAB = 21


def rows(p):
    for i, w in enumerate(p["walls"]):
        yield i, w, None
    for i, w in enumerate(p["walls"]):
        for span in w["spans"]:
            yield i, w, span


def context(w, lo, hi):
    obs = []
    for n in w["neighbours"]:
        overlap = min(n["end"], hi) - max(n["start"], lo)
        if overlap > 0:
            h, d = n["height"], n["distance"]
            obs.append([math.atan2(h, d), h / 10, d / 20, overlap / (hi - lo)])
    return max(obs, default=[0.0] * 4)


def feature(p, i, w, s):
    length = w["length"]
    z = s or dict(f=-1, lo=0, hi=length, use="", area=0)
    lo, hi = z["lo"], z["hi"]
    size = hi - lo
    role = [float(z["use"] == k) for k in (*PERSON, "bath", "unknown")]
    return [
        s is None,
        p["floors"] - 1,
        i / len(p["walls"]),
        *w["normal"],
        length / 12,
        bool(w["doors"]),
        z["f"],
        lo / length,
        hi / length,
        min(size / 6, 3),
        z["area"] / 30,
        size >= 0.9,
        size >= 2.7,
        size >= 4.5,
        *role,
        *context(w, lo, hi),
    ]


def features(p):
    return [feature(p, i, w, s) for i, w, s in rows(p)]


def active(t, box):
    """The same number of potential scalar slots, with conditional nulls."""
    n = t[0]
    twin = n == 2
    mirror = twin and not box and t[1] == 1
    ordinary = n in (1, 2)
    return [
        True,
        twin and not box,
        ordinary,
        twin and not mirror,
        ordinary,
        twin and not mirror,
        n > 0 and t[8] != 1,
        twin and t[9] != 1,
        n > 0,
        twin,
        n > 0,
        twin,
    ]


def window(info, t, j, box):
    row, s, head = info
    twin = t[0] == 2 and t[1] == 1 and not box
    shape = SHAPES[t[8 + j]]
    k = 0 if twin else j
    length = s["hi"] - s["lo"]
    width = length - 0.3 if t[0] == 3 else (6 + t[4 + k]) / 10
    frac = 0 if t[0] == 3 else t[2 + k] / 20
    if twin and j:
        frac = 1 - frac
    left = s["lo"] + 0.15 + frac * (length - 0.3 - width)
    height = width if shape == SHAPES[1] else (9 + t[6 + j]) / 10
    bottom = t[10 + j] / 10 if box else head + (t[10 + j] - 2) / 20 - height
    return dict(
        x=round(left, 8),
        y=round(s["f"] * 3 + bottom, 8),
        w=round(width, 8),
        h=height,
        shape=shape,
        floor=s["f"],
        row=row,
    )


def decode(p, tokens, method):
    walls = []
    for row, (i, w, s) in enumerate(rows(p)):
        t = tokens[row]
        if s is None:
            walls.append(
                dict(
                    length=w["length"],
                    floors=p["floors"],
                    spacing_mm=PITCH[t[3]],
                    belt=(4 + t[2]) / 20,
                    windows=[],
                )
            )
        else:
            info = (row, s, (21 + tokens[i][s["f"]]) / 10)
            count = 1 if t[0] == 3 else t[0]
            walls[i]["windows"].extend(window(info, t, j, method == BOX) for j in range(count))
    return walls

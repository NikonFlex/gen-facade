"""Common action vocabulary, teacher targets and geometric baseline for GF9."""

import json
import random
from itertools import product
from pathlib import Path

ROOT = Path("outputs/gf9")
MATERIALS = ("plaster", "brick", "wood")
TONES = (3, 4, 7, 33, 17, 20)
SIZE = (0, 10, 20, 30)
GEOMETRY = [
    dict(dw=w, up=u, scope=g, material="keep", theme=-1)
    for w, u, g in product(SIZE, SIZE, (0, 1))
    if w or u or not g
]
PAINT = [
    dict(material=m, theme=t)
    for m, pair in zip(MATERIALS, (TONES[:2], TONES[2:4], TONES[4:]), strict=True)
    for t in pair
]
BUDGET = 4


def requests():
    jobs = [
        dict(goal=t, material=m, locked=False)
        for t, m in product((5, 10, 15), MATERIALS)
    ]
    return [*jobs, dict(jobs[3], locked=True)]


def read(name):
    return json.loads((ROOT / name).read_text())


def save(name, value):
    with (ROOT / name).open("x") as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False)


def panel(split):
    items = read(split + ".json")
    docs = [read(f"{split}/{item['id']}.json") for item in items]
    if len(docs) != {"train": 96, "test": 100}[split]:
        raise ValueError("Incomplete panel")
    for item, doc in zip(items, docs, strict=True):
        if (doc["id"], doc["key"]) != (item["id"], item["key"]):
            raise ValueError("Contour changed")
    return docs


def gain_score(base, lux, goal):
    return min(100, max(0, round(10000 * (lux - base) / (base * goal), 8)))


def teach_window(base, rows, job):
    def utility(row):
        r, action = row["result"], row["action"]
        gain = gain_score(base["lux"], r["lux"], job["goal"])
        return gain, r["a"], -len(r["outside"]), -r["windows"], -action["dw"] - action["up"]

    permitted = [
        row for row in rows
        if row["result"]["ok"] and not (job["locked"] and row["action"]["scope"])
    ]
    return max([dict(action=GEOMETRY[0], result=base), *permitted], key=utility)["action"]


def teach_color(rows, material):
    def utility(row):
        r = row["result"]
        return (r["finish"][material], r["a"]) if r["ok"] else (-1, -1)

    options = [r for r in rows if r["action"]["material"] == material]
    if not any(r["result"]["ok"] for r in options):
        return None
    return max(options, key=utility)["action"]["theme"]


def predicted_gain(geom, x, goal):
    # Corresponds to the area and head-height surrogate of GF8.8.
    risk = sum([not x["grid"], x["clear"] < -1e-7, x["lintel"] < 0.34 - 1e-7,
                x["gap"] < 0.38 - 1e-7, x["edge"] < 0.45 - 1e-7, x["aspect"] < -1e-7])
    gain = x["projected"] + 0.5 * geom["up"]
    return -risk, min(goal, gain), -x["glass"], -int(x["heads"] > 0.1500001), -x["delta"]


def rule(doc, job):
    pairs = zip(GEOMETRY[1:], doc["previews"][1:], strict=True)
    valid = [(g, x) for g, x in pairs if not job["locked"] or not g["scope"]]
    valid.sort(key=lambda pair: predicted_gain(*pair, job["goal"]), reverse=True)
    colors = [c for c in doc["colors"] if c["material"] == job["material"]]
    colors.sort(key=lambda x: (x["score"], x["contrast"]), reverse=True)
    first = valid[0][0]
    second = next(g for g, _ in valid if g["up"] != first["up"] or g["dw"] != first["dw"])
    third = next(g for g, _ in valid if g not in (first, second))
    return [
        dict(g, theme=colors[i]["theme"], material=job["material"])
        for g, i in ((first, 0), (second, 0), (first, 1), (third, 0))
    ]


def alternate(a, b):
    # Preserve the priority of each method. A repeated action consumes no extra slot.
    order = []
    for pair in zip(a, b, strict=True):
        for v in pair:
            if v not in order:
                order.append(v)
            if len(order) == BUDGET:
                return order
    raise ValueError("Not enough unique actions")


def validate(order, job):
    if len(order) != BUDGET or len({tuple(sorted(x.items())) for x in order}) != BUDGET:
        raise ValueError("Invalid budget")
    for a in order:
        if job["locked"] and a["scope"]:
            raise ValueError("Forbidden scope")
        if dict(a, material="keep", theme=-1) not in GEOMETRY:
            raise ValueError("Unknown geometry")
        if dict(material=a["material"], theme=a["theme"]) not in PAINT:
            raise ValueError("Unknown finish")



def derange(items):
    if len(items) < 2:
        raise ValueError("Need distinct houses")
    sequence = list(range(len(items)))
    random.Random(782).shuffle(sequence)  # noqa: S311 - reproducible control group
    result = list(items)
    for i, index in enumerate(sequence):
        result[index] = items[sequence[i - 1]]
    return result

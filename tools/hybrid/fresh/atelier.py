"""D28. Собственные схемы объёма. Координата стены слева направо снаружи."""

import json
from pathlib import Path

import numpy as np

from tools.hybrid.fresh.aperture_scores import export

DEST = Path("tmp/hybrid/fresh/handout/atelier")
REPORT = Path("docs/hybrid")
STYLES = ("Северная доска", "Кирпичная усадьба", "Дом прерий", "Светлый модернизм")


def make(plan, i, j, style):
    w, d = 10.4 + i * 0.44, 7.6 + j * 0.31
    levels = 1 + (i + j + 1) % 2
    pitch = 2.95 + 0.1 * ((i + 2 * j) % 3)
    # Центр и ширина входной зоны, поперечная граница между улицей и садом.
    hall = 2.6 + 0.2 * (i % 3)
    center = w / 2 + ((j % 3) - 1) * 0.36
    split = d * (0.44 + 0.025 * (i % 4))
    left, right = center - hall / 2, center + hall / 2
    h = dict(
        id=f"{plan + 1:02d}-{style + 1}",
        plan=plan,
        style=style,
        levels=levels,
        split="train" if plan < 60 else "test",
        w=w,
        d=d,
        pitch=pitch,
        center=center,
        hall=hall,
        cross=split,
        roof=["gable", "hip", "low", "flat"][style],
        overhang=[0.35, 0.48, 0.96, 0.16][style],
        rise=[w * 0.30, d * 0.32, d * 0.155, 0.32][style],
    )
    openings = []
    for level in range(levels):
        for side in "SENW":
            front = side in "SN"
            length = w if front else d
            cells = [(0, left), (left, right), (right, w)] if front else [(0, split), (split, d)]
            for k, (a, b) in enumerate(cells):
                middle = front and k == 1
                door = middle and not level
                garden = side == "N" and not level
                utility = side == "E" and k == 0
                paired = front and not middle and style in (0, 1) and min(left, w - right) >= 4.45
                for frac in (0.27, 0.73) if paired else (0.5,):
                    x = a + (b - a) * frac
                    upper = pitch - [0.59, 0.55, 0.68, 0.38][style]
                    low = [0.54, 0.72, 1.04, 0.34][style] + 0.12 * level
                    width = [1.06, 1.21, 2.52, 2.18][style]
                    if garden:
                        low = 0.22
                        width *= 1.24
                    if utility:
                        low = 1.48
                        width = 1.14
                    if middle:
                        width = [0.98, 1.1, 1.85, 1.26][style]
                    if door:
                        low = 0.0
                        width = 1.94 if garden else 1.14
                    width = min(width, 2 * min(x - a, b - x) - 0.65)
                    openings.append(
                        dict(
                            side=side,
                            level=level,
                            x=length - x if side in "NW" else x,
                            width=width,
                            low=low,
                            top=upper,
                            kind=("patio" if garden else "entry") if door else "window",
                            cell=k,
                        )
                    )
    h["openings"] = openings
    return json.loads(json.dumps(h), parse_float=lambda x: round(float(x), 5))


def collection():
    order = np.random.default_rng(78328).permutation(80)
    return [
        make(n, int(key % 10), int(key // 10), s) for n, key in enumerate(order) for s in range(4)
    ]


def check(h):
    ops = h["openings"]
    gaps = []
    sides = {}
    for level in range(h["levels"]):
        for side in "SENW":
            length = h["w"] if side in "SN" else h["d"]
            row = sorted(
                (o for o in ops if o["level"] == level and o["side"] == side), key=lambda o: o["x"]
            )
            prev = 0
            for o in row:
                if not 0 <= o["low"] < o["top"] <= h["pitch"] - 0.25 or o["width"] <= 0:
                    raise ValueError("Высота или ширина")
                gaps.append(o["x"] - o["width"] / 2 - prev)
                prev = o["x"] + o["width"] / 2
            gaps.append(length - prev)
            sides[side, level] = [o["x"] for o in row]
    if min(gaps) < 0.3 or any(sum(o["kind"] == k for o in ops) != 1 for k in ("entry", "patio")):
        raise ValueError("Простенок, угол или дверь")
    if h["levels"] == 2 and any(sides[s, 0] != sides[s, 1] for s in "SENW"):
        raise ValueError("Потеря оси")
    result = dict(
        id=h["id"],
        split=h["split"],
        style=h["style"],
        levels=h["levels"],
        windows=len(ops) - 2,
        min_gap=min(gaps),
    )
    for side in "SENW":
        area = sum(o["width"] * (o["top"] - o["low"]) for o in ops if o["side"] == side)
        result[side] = area / ((h["w"] if side in "SN" else h["d"]) * h["pitch"] * h["levels"])
    return result


if __name__ == "__main__":
    items = collection()
    DEST.mkdir(parents=True, exist_ok=True)
    export([check(h) for h in items], REPORT / "atelier.tsv")
    (DEST / "homes.json").write_text(json.dumps(items, separators=(",", ":"), allow_nan=False))

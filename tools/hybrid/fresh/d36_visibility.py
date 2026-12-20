"""Tabulate D36 pixel differences without treating them as preference labels."""

import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

ROOT = Path("tmp/hybrid/fresh/d36")
DOC = Path("docs/hybrid")
THRESHOLDS = (8, 24, 48)
PALETTE = {"source", "chalk", "timber"}


def load(name):
    for file in sorted((ROOT / name).glob("*.tsv")):
        with file.open() as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                yield {k: v if k in {"kind", "a", "b"} else int(v) for k, v in row.items()}


def groups(rows):
    by_pair = defaultdict(dict)
    for r in rows:
        key = (r["home"], r["white"], r["a"], r["b"])
        angle = r["az"], r["el"]
        if angle in by_pair[key]:
            raise ValueError(f"duplicate {key} {angle}")
        by_pair[key][angle] = r
    return by_pair


def write(name, rows):
    with (DOC / f"d36-{name}.tsv").open("w") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def ratio(r):
    return round(100 * r["px24"] / (r["width"] * r["height"]), 5)


def measures(rows):
    out = {"frames": len(rows)}
    for t in THRESHOLDS:
        out[f"zero{t}"] = sum(r[f"px{t}"] == 0 for r in rows)
    out["median_pct"] = round(median(map(ratio, rows)), 5)
    out["max_pct"] = max(map(ratio, rows))
    return out


def standard(name):
    expected = 336 if name == "views" else 30
    pairs = groups(load(name))
    clear = groups(load("clear"))
    if len(pairs) != expected or len(clear) != 30:
        raise ValueError("Incomplete render")
    rows = []
    for key, angles in sorted(pairs.items()):
        h, white, a, b = key
        six = [angles[i, 0] for i in range(6)]
        best = max(six, key=lambda x: x["px24"])
        data = dict(home=h, white=white, a=a, b=b, initial=ratio(six[0]), best=best["az"])
        data.update(measures(six))
        data.update({f"pixels{i}": angles[i, 0]["px24"] for i in range(7)})
        if name == "rows":
            data["clear"] = clear[key][7, 0]["px24"]
        rows.append(data)
    write(f"{name}-visibility", rows)
    print(name, "initial blank", sum(not x["pixels0"] for x in rows), "of", len(rows))
    return rows


def orbit():
    pairs = groups(load("orbit"))
    expected = {(a, e) for a in range(0, 360, 15) for e in [0, 15, 30]}
    if len(pairs) != 336 or any(set(p) != expected for p in pairs.values()):
        raise ValueError("Incomplete 72-angle sweep")
    rows = []
    levels = defaultdict(list)
    for key, angles in sorted(pairs.items()):
        h, white, a, b = key
        top = max(angles.values(), key=lambda x: x["px24"])
        data = dict(home=h, white=white, a=a, b=b, az=top["az"], el=top["el"])
        data.update(measures(list(angles.values())))
        rows.append(data)
        if a != "source" or (white and b in PALETTE):
            continue
        for r in angles.values():
            levels[white, b, r["el"]].append(r)
    write("orbit", rows)
    write("levels", [dict(white=w, b=b, el=e, **measures(v)) for (w, b, e), v in levels.items()])


if __name__ == "__main__":
    standard("views")
    standard("rows")
    orbit()

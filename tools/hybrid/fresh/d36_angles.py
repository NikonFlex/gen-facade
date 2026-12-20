"""Evaluate sets of co-elevated cameras on the same pair of models."""

import argparse
import csv
from collections import Counter, defaultdict

from tools.hybrid.fresh.d36_visibility import DOC, PALETTE, THRESHOLDS, groups, load, write


def coverage(angles, elevation, count, spacing=15):
    step = 360 // count
    out = Counter(dict(n=0, small=0, zero8=0, zero24=0, zero48=0))
    for base in range(0, step, spacing):
        rows = [angles[a, elevation] for a in range(base, 360, step)]
        out["n"] += 1
        for t in THRESHOLDS:
            out[f"zero{t}"] += int(all(r[f"px{t}"] == 0 for r in rows))
        out["small"] += int(all(1000 * r["px24"] < r["width"] * r["height"] for r in rows))
    return out


def evaluate(folder, spacing=15):
    pairs = groups(load(folder))
    if len(pairs) != (336 if folder == "orbit" else 30):
        raise ValueError(f"Incomplete {folder}")
    output, sums = [], defaultdict(Counter)
    for (home, white, a, b), angles in sorted(pairs.items()):
        if folder == "orbit" and (a != "source" or (white and b in PALETTE)):
            continue
        for elevation in [0, 15, 30]:
            for count in [1, 2, 4]:
                stats = coverage(angles, elevation, count, spacing)
                row = dict(home=home, white=white, a=a, b=b, el=elevation, views=count)
                output.append({**row, **stats})
                sums[white, elevation, count].update(stats)
    write(folder + f"-detail-{spacing}", output)
    return [
        dict(series=folder, spacing=spacing, white=w, el=e, views=c, **s)
        for (w, e, c), s in sorted(sums.items())
    ]


def display_conditions(spacing):
    """Analyze the actual pair types separately, with one vote per distinct configuration."""
    index = {}
    for folder in ("orbit", "row_orbit"):
        for (h, gray, a, b), angles in groups(load(folder)).items():
            index[h, gray, *sorted([a, b])] = angles
    sums = defaultdict(Counter)
    with (DOC / "d36-displays.tsv").open() as stream:
        for record in csv.DictReader(stream, delimiter="\t"):
            gray = int(record["white"])
            pair = int(record["home"]), gray, record["left"], record["right"]
            for el in [0, 15, 30]:
                for n in [1, 2, 4]:
                    stats = coverage(index[pair], el, n, spacing)
                    sums[record["factor"], gray, el, n].update(stats)
    return [
        dict(factor=f, white=w, el=e, views=c, **s)
        for (f, w, e, c), s in sorted(sums.items())
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--spacing", type=int, choices=[15, 30], default=15)
    step = parser.parse_args().spacing
    write(f"angles-{step}", evaluate("orbit", step) + evaluate("row_orbit", step))
    write(f"conditions-{step}", display_conditions(step))

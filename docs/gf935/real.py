"""DEV82 TRAIN → VAL. Контроль по словарю размеров, не имеющий доступа к композиции."""

import csv
import json
import sys
from itertools import combinations
from pathlib import Path
from statistics import mean

import numpy
from measure import BASE, HERE, SEEDS, overlap, rects, trials, walls
from transfer import examples, features, rank, variants


def manual(folder, key, split):
    record = json.loads((folder / f"{key}.json").read_text())
    if record["id"] != key or record["split"] != split:
        raise ValueError(key)
    sheet = record["sheet"]
    spec = sheet["spec"]
    plan = dict(wings=[dict(eave_height_m=sum(spec["floor_heights_m"]))], walls=[], openings=[])
    for side in record["plan"]["sides"]:
        i = side["index"]
        plan["walls"].append(
            dict(wall_id=i, start=dict(x=0, y=0), end=dict(x=side["length_m"], y=0))
        )
        for door in side["openings"]:
            if door["kind"] == "entrance" and not plan["openings"]:
                plan["openings"].append(
                    dict(
                        is_main_entrance=True,
                        wall_id=i,
                        offset_m=door["x_m"],
                        width_m=door["width_m"],
                        height_m=2.1,
                        sill_m=0,
                    )
                )
    for f in sheet["facades"]:
        for e in f["elements"]:
            if e["cls"] == "window":
                plan["openings"].append(
                    dict(
                        is_main_entrance=False,
                        wall_id=f["side"]["index"],
                        offset_m=e["x_m"],
                        width_m=e["w_m"],
                        height_m=e["h_m"],
                        sill_m=max(0, e["y_m"] - spec["plinth_m"]),
                    )
                )
    return plan


def exclusions(plan):
    dims = {k: w for k, w, _ in walls(plan)}
    h = plan["wings"][0]["eave_height_m"]
    seq = list(rects(plan))
    flags = []
    if not any(not o[-1] for o in seq):
        flags.append("empty")
    if any(not (-1e-7 <= x < u <= dims[k] + 1e-7) for k, x, _, u, _, _ in seq):
        flags.append("horizontal")
    if any(not 0 <= y < v <= h + 1e-7 for _, _, y, _, v, _ in seq):
        flags.append("vertical")
    if any(overlap(a, b) >= 1e-7 for a, b in combinations(seq, 2)):
        flags.append("overlap")
    return flags


def corpus(root):
    data = {"train": {}, "val": {}}
    with (HERE.parent / "data/dev82-v2.csv").open() as stream:
        for r in csv.DictReader(stream):
            s, k = r["split"], r["id"]
            if s not in data or r["clean"] != "1" or k in ("st-24648", "st-51609"):
                continue
            p = manual(root.parent / "dev82-replay/manual", k, s)
            if not exclusions(p):
                data[s][k] = p
            else:
                print("excluded", s, k, *exclusions(p))
    return data


def size(r):
    return round(r[3] - r[1], 3), round(r[4] - r[2], 3)


def resize(a, b):
    half = (b[3] - b[1]) / 2
    center = (a[1] + a[3]) / 2
    return a[0], center - half, a[2], center + half, a[2] + b[4] - b[2], False


def swap(plan):
    seq = list(rects(plan))
    dims = {k: w for k, w, _ in walls(plan)}
    h = plan["wings"][0]["eave_height_m"]
    for i, j in combinations(range(len(seq)), 2):
        a, b = seq[i], seq[j]
        if a[-1] or b[-1] or size(a) == size(b):
            continue
        alt = seq.copy()
        alt[i], alt[j] = resize(a, b), resize(b, a)
        if any(o[1] < 0 or o[3] > dims[o[0]] or o[4] > h for o in (alt[i], alt[j])):
            continue
        if all(overlap(v, w) < 1e-7 for v, w in combinations(alt, 2)):
            yield "swap", alt


def shortcuts(seq, catalog):
    sizes = [size(r) for r in seq if not r[-1]]
    return numpy.array([sum(s in catalog for s in sizes), -len(set(sizes))])


def contrasts(panel, catalog):
    for p in panel:
        lengths = {k: w for k, w, _ in walls(p)}
        seq = list(rects(p))
        original = features(seq, lengths)
        base = shortcuts(seq, catalog)
        rows = []
        for k, alt in [*variants(p), *swap(p)]:
            delta = original - features(alt, lengths)
            # Убираем шум округления, когда набор размеров сохраняется.
            delta[abs(delta) < 1e-10] = 0
            rows.append((k, delta, 0.5 + 0.5 * numpy.sign(base - shortcuts(alt, catalog))))
        yield rows


def evaluate(train, panels):
    catalog = {size(r) for p in train for r in rects(p) if not r[-1]}
    x = numpy.array([v for p in train for _, v in examples(p)])
    print("training houses", len(train), "pairs", len(x))
    for name, panel in panels.items():
        obs = list(contrasts(panel, catalog))
        for kind in ("shift", "width", "height", "swap"):
            scores, dummy, n = [], [], 0
            for row in obs:
                subset = [(v, s) for k, v, s in row if k == kind]
                if not subset:
                    continue
                n += len(subset)
                scores.append(rank(x, numpy.array([v for v, _ in subset])))
                dummy.append(numpy.mean([s for _, s in subset], axis=0))
            yield (
                name,
                kind,
                len(scores),
                n,
                round(mean(scores), 4),
                *numpy.mean(dummy, axis=0).round(4),
            )


def run(root):
    data = corpus(root)
    panels = dict(manual=list(data["val"].values()))
    for i, label in enumerate(("knn", "mlp")):
        panels[label] = [p[i] for k, _, p in trials(root, SEEDS[0], BASE) if k in data["val"]]
    with (HERE / "real.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["panel", "change", "houses", "pairs", "rank", "catalog", "few_sizes"])
        writer.writerows(evaluate(list(data["train"].values()), panels))


if __name__ == "__main__":
    run(Path(sys.argv[1]))

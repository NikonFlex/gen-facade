"""Можно ли переносить слабую метку «оригинал предпочтительнее» между искажениями?"""

import csv
import sys
from itertools import combinations
from pathlib import Path
from statistics import mean, pstdev

import numpy
from measure import BASE, HERE, SEEDS, overlap, rects, trials, walls


def features(seq, lengths):
    windows = [r for r in seq if not r[-1]]
    widths = [r[3] - r[1] for r in windows]
    heights = [r[4] - r[2] for r in windows]
    edge = [min(r[1], lengths[r[0]] - r[3]) for r in windows]
    centers = [abs((r[1] + r[3]) / lengths[r[0]] - 1) for r in windows]
    pairs = [(a, b) for a, b in combinations(windows, 2) if a[0] == b[0]]
    gaps = [abs(a[1] + a[3] - b[1] - b[3]) / 2 for a, b in pairs if abs(a[2] - b[2]) < 1]
    return numpy.array(
        [
            mean(widths),
            pstdev(widths),
            mean(heights),
            pstdev(heights),
            min(edge),
            mean(edge),
            mean(centers),
            pstdev(centers),
            mean(gaps or [0]),
            pstdev(gaps or [0]),
            mean([abs(a[4] - b[4]) for a, b in pairs] or [0]),
        ]
    )


def changes(r):
    side, x, y, u, v, door = r
    for d in (-0.25, 0.25):
        yield "shift", (side, x + d, y, u + d, v, door)
        yield "width", (side, x - d / 2, y, u + d / 2, v, door)
        yield "height", (side, x, y, u, v + d, door)


def variants(plan):
    lengths = {k: w for k, w, _ in walls(plan)}
    h = plan["wings"][0]["eave_height_m"]
    seq = list(rects(plan))
    for i, r in enumerate(seq):
        if r[-1]:
            continue
        others = seq[:i] + seq[i + 1 :]
        for kind, b in changes(r):
            if b[1] < 0 or b[3] > lengths[b[0]] or b[4] > h or b[3] <= b[1] or b[4] <= b[2]:
                continue
            if all(overlap(b, o) < 1e-8 for o in others):
                yield kind, [*others, b]


def examples(plan):
    lengths = {k: w for k, w, _ in walls(plan)}
    original = features(list(rects(plan)), lengths)
    for kind, variant in variants(plan):
        yield kind, original - features(variant, lengths)


def weights(train):
    # Парная гребневая регрессия без смещения. Обратная пара даёт тот же вклад.
    scale = numpy.maximum(numpy.std(train, axis=0), 1e-6)
    x = train / scale
    w = numpy.linalg.solve(x.T @ x + numpy.eye(x.shape[1]), x.sum(axis=0))
    return w / scale


def rank(train, test):
    score = test @ weights(train)
    return ((score > 1e-8) + 0.5 * (abs(score) <= 1e-8)).mean()


def run(root):
    data = {
        (house, i): list(examples(p))
        for house, _, plans in trials(root, SEEDS[0], BASE)
        for i, p in enumerate(plans)
    }
    houses = sorted({h for h, _ in data})
    for source in ("shift", "width", "height", "mix"):
        for target in ("shift", "width", "height"):
            scores = []
            for hold in houses:
                train = [
                    x
                    for (h, _), rows in data.items()
                    if h != hold
                    for k, x in rows
                    if source in (k, "mix")
                ]
                test = [x for i in (0, 1) for k, x in data[hold, i] if k == target]
                scores.append(rank(numpy.array(train), numpy.array(test)))
            n = sum(k == target for rows in data.values() for k, _ in rows)
            yield source, target, n, round(mean(scores), 4), sum(x > 0.5 for x in scores)


if __name__ == "__main__":
    with (HERE / "transfer.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["train", "test", "pairs", "accuracy", "above_half_houses"])
        writer.writerows(run(Path(sys.argv[1])))

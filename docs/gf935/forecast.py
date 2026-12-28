"""Замороженные прогнозы знака до голосов. Ключ формы сюда не входит."""

import csv
import sys
from pathlib import Path

import numpy
from measure import BASE, HERE, SEEDS, attributes, rects, trials, walls
from real import corpus, size
from transfer import examples, features, weights


def sign(x):
    return int(numpy.sign(round(float(x), 8)))


def predict(root):
    data = corpus(root)
    train = [row for p in data["train"].values() for row in examples(p)]
    models = {
        k: weights(numpy.array([x for kind, x in train if k in ("mix", kind)]))
        for k in ("mix", "shift", "width", "height")
    }
    for house, rows, plans in trials(root, SEEDS[0], BASE):
        a, b = [attributes(r, p) for r, p in zip(rows, plans, strict=True)]
        lengths = {k: w for k, w, _ in walls(plans[0])}
        v, u = [features(list(rects(p)), lengths) for p in plans]
        sizes = [len({size(r) for r in rects(p) if not r[-1]}) for p in plans]
        yield dict(
            house=house,
            rules=sign(b["rules"] - a["rules"]),
            f1=sign(b["f1"] - a["f1"]),
            few_sizes=sign(sizes[0] - sizes[1]),
            **{k: sign((u - v) @ w) for k, w in models.items()},
        )


if __name__ == "__main__":
    rows = list(predict(Path(sys.argv[1])))
    with (HERE / "forecast.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for k in list(rows[0])[1:]:
        print(k, [sum(r[k] == i for r in rows) for i in (-1, 0, 1)])

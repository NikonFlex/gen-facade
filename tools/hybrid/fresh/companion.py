"""D16. Контроль ценности одного указания на связанную сторону."""

import json
from statistics import mean

import numpy as np

from tools.hybrid.fresh.aperture_scores import export
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.house_choice import catalog, plans
from tools.hybrid.fresh.house_controls import INDEX
from tools.hybrid.fresh.house_scores import DOC, counts, scores
from tools.hybrid.fresh.measure import f1

NAMES = ("step26", "step3", "step42")


def scenarios(a, b, s):
    for same, other in ((a, b), (b, a)):
        for t in range(4):
            if t != s:
                data = other.copy()
                data[:, [s, t]] = same[:, [s, t]]
                yield data, t


def policies(data, s, base, companion):
    quality = scores(data[:, [s]]).mean(0)
    winners = np.flatnonzero(abs(quality - quality.max()) < 1e-10)
    rest = [t for t in range(4) if t != s]
    target = data[1, rest]
    default = target[:, base].sum(0)
    changes = target[:, winners] - target[:, [base]]

    def value(triples):
        return mean(f1(int(n), int(tp), int(total)) for n, tp, total in triples)

    single = {t: value(default + changes[i]) for i, t in enumerate(rest)}
    result = dict(
        base=f1(*map(int, default)),
        all=value(default + changes.sum(0)),
        opposite=single[(s + 2) % 4],
        random=mean(single.values()),
        worst=min(single.values()),
        best=max(single.values()),
        tied=float(len(winners) > 1),
    )
    if companion is not None:
        same = single[companion]
        wrong = mean(single[t] for t in rest if t != companion)
        result.update(same=same, wrong=wrong, two_thirds=(2 * same + wrong) / 3)
    return result


def sample(a, b, base):
    for s in range(4):
        if a[0, s, 0, 2] == 0:
            continue
        variants = scenarios(a, b, s) if b is not None else [(a, None)]
        for data, t in variants:
            yield policies(data, s, base, t)


def sets(seed=783131):
    metrics = ("x50", "x75")
    for rows, versions in plans(256, seed):
        ids = catalog(rows)[INDEX]
        varied = counts(rows, ids, versions["varied"], metrics)
        dense = counts(rows, ids, versions["dense"], metrics)
        yield "paired", varied, dense
        yield "varied", varied, None
        yield "dense", dense, None
    for path in inputs():
        rows = json.loads((path / "blind.json").read_text())
        ids = catalog(rows)[INDEX]
        truth = json.loads((path / "truth.json").read_text())
        groups = [
            [o for o in truth if (o["side"], o["level"]) == (r["side"], r["level"])] for r in rows
        ]
        if sum(map(len, groups)) != len(truth):
            raise ValueError(path.name)
        yield path.name, counts(rows, ids, groups, metrics), None


def average(items):
    return {k: float(mean(x[k] for x in items)) for k in items[0]}


def main():
    grouped = {}
    for name, a, b in sets():
        for i, method in enumerate(NAMES):
            records = list(sample(a, b, i))
            grouped.setdefault((name, method), []).append(average(records) if records else None)
    out = []
    for (name, method), values in grouped.items():
        valid = [v for v in values if v]
        result = average(valid)
        if name == "paired":
            if abs(result["opposite"] - result["random"]) > 1e-9:
                # На прямоугольнике одинаковые длины могут менять качество одной оси.
                print(method, "opposite minus random", result["opposite"] - result["random"])
            if abs(result["random"] - (result["same"] + 2 * result["wrong"]) / 3) >= 1e-9:
                raise ValueError("Разошлось ожидание случайной подсказки")
        else:
            result.update(same="NA", wrong="NA", two_thirds="NA")
        out.append(
            dict(
                dataset=name,
                method=method,
                plans=len(valid),
                excluded=len(values) - len(valid),
                **result,
            )
        )
    export(out, DOC / "companion.tsv")


if __name__ == "__main__":
    main()

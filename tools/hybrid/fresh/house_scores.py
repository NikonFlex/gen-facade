"""D13 и D14. Сначала прогнозы, затем сопоставление со скрытыми целями."""
import json
from collections import defaultdict
from pathlib import Path

import numpy

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.bays import layouts
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.house_choice import (
    SCHEMES,
    SIDES,
    catalog,
    estimates,
    order,
    plans,
    ranked,
    spans,
    train,
)
from tools.hybrid.fresh.measure import evaluate
from tools.hybrid.fresh.shortlist_scores import expected
from tools.hybrid.fresh.tables import export, group_targets

DOC = Path("docs/hybrid")


def counts(rows, ids, groups, metrics):
    data = numpy.zeros((len(metrics), 4, len(ids), 3), dtype=int)
    pools = [[] for _ in rows]
    for k, (i, lo, hi) in enumerate(spans(rows)):
        pools[i].append((k, layouts(lo, hi)))
    for i, (row, group) in enumerate(zip(rows, groups, strict=True)):
        side = SIDES.index(row["side"])
        cache = {}
        for j, recipe in enumerate(ids):
            key = tuple(recipe[k] for k, _ in pools[i])
            if key not in cache:
                boxes = [o for k, pool in pools[i] for o in pool[recipe[k]]]
                cache[key] = [(*evaluate(boxes, group, m), len(group)) for m in metrics]
            data[:, side, j] += cache[key]
    return data


def scores(data):
    n, hit, total = data.sum(axis=1).transpose(2, 0, 1)
    return numpy.divide(
        2.0 * hit, n + total, out=numpy.ones_like(hit, dtype=float), where=n + total > 0
    )


def panel(values, picks):
    best = values.max()
    first = values[picks[0]]
    offered = values[picks]
    good = float(best > 0)
    return dict(
        first=first,
        mean=offered.mean(),
        best3=offered.max(),
        ceiling=best,
        zero=1 - good,
        exact=float(first == best),
        positive_hit=good * (first == best),
        covered=good * (offered.max() == best),
    )


def blind(ids, prediction, data, metrics):
    from tools.hybrid.fresh.completion import PARAMS

    distinct = order(ids, numpy.zeros(len(ids)), False)
    f = scores(data)
    for m, values in zip(metrics, f, strict=True):
        choices = values[distinct].tolist()
        controls = dict(
            random=expected(choices, 1),
            random3=expected(choices, 3),
            step3=values[SCHEMES.index((3.0, 1.2))],
            step42=values[SCHEMES.index((4.2, 1.8))],
            unique=len(distinct),
        )
        for seed, by_source in zip(PARAMS["seeds"], prediction.transpose(1, 0, 2, 3), strict=True):
            for rev in (False, True):
                for name, picks in ranked(ids, by_source.mean(-1), rev).items():
                    yield (m, name, seed, int(rev)), controls | panel(values, picks)


def transfer_order(predicted, mask, visible):
    # Фасад-подсказка участвует только как дополнительный ключ сортировки.
    base = predicted[:, mask].mean(-1)
    quality = scores(visible[:2]).mean(0)
    return int(base.argmax()), int(numpy.lexsort((-base, -quality))[0])


def transfer(rows, ids, prediction, data, control):
    from tools.hybrid.fresh.completion import PARAMS

    side = numpy.array([SIDES.index(rows[i]["side"]) for i, _, _ in spans(rows)])
    for s in range(4):
        for seed, pred in zip(PARAMS["seeds"], prediction.mean(0), strict=True):
            base, guided = transfer_order(pred, side != s, data[:, [s]])
            wrong = (
                transfer_order(pred, side != s, control[:, [s]])[1] if control is not None else None
            )
            for split, select in [("rest", [1, 2, 3]), ("opposite", [2]), ("adjacent", [1, 3])]:
                values = scores(data[:2, [(s + i) % 4 for i in select]])
                for m, v in zip(("x50", "x75"), values, strict=True):
                    result = dict(
                        blind=v[base],
                        guided=v[guided],
                        ceiling=v.max(),
                        gain=float(v[guided] > v[base]),
                        loss=float(v[guided] < v[base]),
                    )
                    if wrong is not None:
                        result["wrong"] = v[wrong]
                    yield (m, split, seed), result


def examples(nets):
    for rows, versions in plans(256):
        ids = catalog(rows)
        pred = estimates(rows, ids, nets)
        metrics = ("x50", "x75")
        data = {k: counts(rows, ids, v, metrics) for k, v in versions.items()}
        for name, a in data.items():
            alt = data["dense"] if name == "varied" else data["varied"]
            if name == vocab.MIXED_SAMPLE:
                alt = numpy.stack(
                    [data["varied" if s % 2 else "dense"][:, s] for s in range(4)], axis=1
                )
            yield name, rows, ids, pred, a, alt, metrics
    for path in inputs():
        rows = json.loads((path / "blind.json").read_text())
        ids = catalog(rows)
        pred = estimates(rows, ids, nets)
        truth = json.loads((path / "truth.json").read_text())
        groups = group_targets(rows, truth)
        metrics = ("x50", "x75", "mask50", "mask75")
        yield path.name, rows, ids, pred, counts(rows, ids, groups, metrics), None, metrics


def summarize(d, keys):
    for key, items in d.items():
        row = dict(zip(keys, key, strict=True), cases=len(items))
        row.update(
            {name: round(float(numpy.mean([r[name] for r in items])), 8) for name in items[0]}
        )
        if "zero" in row:
            n = sum(1 - r["zero"] for r in items)
            for k in ("positive_hit", "covered"):
                row[k] = round(sum(r[k] for r in items) / n, 8) if n else "NA"
        else:
            row.setdefault("wrong", "NA")
        yield row


def configure_training():
    import torch

    from tools.hybrid.fresh.completion import PARAMS

    torch.set_num_threads(PARAMS["threads"])
    torch.use_deterministic_algorithms(True)
    return PARAMS


def main():
    configure_training()
    nets = list(train())
    choices, guided = defaultdict(list), defaultdict(list)
    for name, rows, ids, pred, data, alt, metrics in examples(nets):
        for key, r in blind(ids, pred, data, metrics):
            choices[name, *key].append(r)
        for key, r in transfer(rows, ids, pred, data, alt):
            guided[name, *key].append(r)
    export(
        list(summarize(choices, ("dataset", "metric", "method", "seed", "reverse"))),
        DOC / "house-choice.tsv",
    )
    export(
        list(summarize(guided, ("dataset", "metric", "split", "seed"))), DOC / "house-transfer.tsv"
    )


if __name__ == "__main__":
    main()

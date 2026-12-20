"""D15. Три фиксированные схемы и контроль симметрии плана."""

from collections import defaultdict

import numpy as np
import torch

from tools.hybrid.fresh.aperture_scores import export
from tools.hybrid.fresh.completion import PARAMS
from tools.hybrid.fresh.house_choice import SCHEMES, SIDES, spans, train
from tools.hybrid.fresh.house_scores import DOC, examples, scores, transfer_order

RECIPES = [(2.6, 0.9), (3.0, 1.2), (4.2, 1.8)]
INDEX = [SCHEMES.index(key) for key in RECIPES]


def fixed(ids):
    unique = {}
    for i in INDEX:
        unique.setdefault(tuple(ids[i]), i)
    return list(unique.values())


def relations(pattern, hint):
    for d in (1, 2, 3):
        t = (hint + d) % 4
        yield (
            "same" if d == 2 else "different",
            "same" if pattern[t] == pattern[hint] else "different",
            t,
        )


def predictions(side, s, pred, observed):
    mask = side != s
    first, hint = transfer_order(pred, mask, observed)
    _, rev = transfer_order(pred[::-1], mask, observed[:, :, ::-1])
    return first, hint, len(pred) - 1 - rev


def effects(side, pred, data, alt):
    for s in range(4):
        observed = data[:, [s]]
        a, b, rev = predictions(side, s, pred, observed)
        kind = "present" if observed[0, 0, 0, 2] else "empty"
        yield ("rest", kind, "all"), scores(data[:, np.arange(4) != s]), a, b, rev
        if alt is None or kind == "empty":
            continue
        for pattern in ("ABAB", "AABB"):
            for length, recipe, t in relations(pattern, s):
                target = data if recipe == "same" else alt
                if target[0, t, 0, 2]:
                    yield (pattern, length, recipe), scores(target[:, [t]]), a, b, rev


def report(results, keys, columns):
    for key, values in results.items():
        means = np.mean(values, axis=0).tolist()
        yield dict(
            zip(keys, key, strict=True), cases=len(values), **dict(zip(columns, means, strict=True))
        )


def main():
    torch.set_num_threads(PARAMS["threads"])
    torch.use_deterministic_algorithms(True)
    fixed_results, transfers = defaultdict(list), defaultdict(list)
    for name, rows, ids, pred, data, alt, metrics in examples(list(train())):
        indices = fixed(ids)
        for metric, v in zip(metrics, scores(data), strict=True):
            fixed_results[name, metric].append(
                [
                    len(indices),
                    v[indices].mean(),
                    v[indices].max(),
                    v.max(),
                    float(v[indices].max() == v.max()),
                ]
            )
        side = np.array([SIDES.index(rows[i]["side"]) for i, _, _ in spans(rows)])
        for seed, net in zip(PARAMS["seeds"], pred.mean(0), strict=True):
            for key, values, a, b, rev in effects(side, net, data, alt):
                if key[0] != "rest" and name == "mixed":
                    continue
                for m, v in zip(metrics, values, strict=True):
                    transfers[name, seed, m, *key].append(
                        [
                            v[a],
                            v[b],
                            v[rev],
                            *v[INDEX],
                            v.max(),
                            float(v[b] > v[a]),
                            float(v[b] < v[a]),
                        ]
                    )
    export(
        list(
            report(
                fixed_results, ("dataset", "metric"), ("unique", "mean", "best", "ceiling", "exact")
            )
        ),
        DOC / "house-fixed.tsv",
    )
    export(
        list(
            report(
                transfers,
                ("dataset", "seed", "metric", "pattern", "length_or_hint", "mechanism"),
                (
                    "blind",
                    "guided",
                    "reverse",
                    "step26",
                    "step3",
                    "step42",
                    "ceiling",
                    "gain",
                    "loss",
                ),
            )
        ),
        DOC / "house-controls.tsv",
    )


if __name__ == "__main__":
    main()

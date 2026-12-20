"""D17. Отрыв лучшей схемы на открытом фасаде и перенос на скрытые."""

from collections import defaultdict
from math import lcm
from statistics import mean

import numpy as np

from tools.hybrid.fresh.aperture_scores import export
from tools.hybrid.fresh.companion import NAMES, scenarios, sets
from tools.hybrid.fresh.house_scores import DOC, scores


def decisions(data, s, base):
    visible = scores(data[:, [s]]).mean(0)
    margin = visible.max() - np.sort(visible)[-2]
    choices = np.flatnonzero(abs(visible - visible.max()) < 1e-10)
    rest = scores(data[:, np.arange(4) != s])[1]
    for i in choices:
        yield None if i == base else (float(margin), float(rest[base]), float(rest[i]))


def samples(a, b, base):
    # Равный вес каждой открытой стороны, затем каждого варианта и победителя ничьей.
    groups = []
    weight = lcm(*range(1, a.shape[2] + 1))
    for s in range(4):
        if not a[0, s, 0, 2]:
            continue
        variants = scenarios(a, b, s) if b is not None else [(a, None)]
        for data, _ in variants:
            results = list(decisions(data, s, base))
            groups.extend(results * (weight // len(results)))
    return groups


def summarize(plans, threshold):
    def measure(fn):
        return mean(sum(fn(*r) for r in plan if r is not None) / len(plan) for plan in plans)

    def within(plan):
        eligible = [r for r in plan if r is not None]
        if not eligible:
            return 0.0
        p = mean(m >= threshold for m, _, _ in eligible)
        return p * sum(b - a for _, a, b in eligible) / len(plan)

    eligible = measure(lambda m, a, b: 1)
    changed = measure(lambda m, a, b: m >= threshold)
    delta = measure(lambda m, a, b: (b - a) if m >= threshold else 0)
    overall = measure(lambda m, a, b: b - a)
    return dict(
        eligible=eligible,
        changed=changed,
        delta=delta,
        random_delta=overall * changed / eligible if eligible else 0.0,
        within_plan=mean(map(within, plans)),
        gain=measure(lambda m, a, b: m >= threshold and b > a),
        loss=measure(lambda m, a, b: m >= threshold and b < a),
    )


def main():
    grouped = defaultdict(list)
    for name, a, b in sets(seed=783171):
        for i, method in enumerate(NAMES):
            grouped[name, method].append(samples(a, b, i))
    rows = []
    for (name, method), values in grouped.items():
        valid = [v for v in values if v]
        for threshold in (0.0, 0.25, 0.5):
            rows.append(
                dict(
                    dataset=name,
                    method=method,
                    threshold=threshold,
                    plans=len(valid),
                    excluded=len(values) - len(valid),
                    **summarize(valid, threshold),
                )
            )
    export(rows, DOC / "margin.tsv")


if __name__ == "__main__":
    main()

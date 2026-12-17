"""Статистика для фиксированного дизайна gf#713 — соперники против одного якоря."""

import numpy

SEED = 713
ITERATIONS = 10_000
HOUSES = 48
GROUPS = 8
METHODS = ("anchor", "gpt", "manual", "raster", "random")


def divide(a, b):
    with numpy.errstate(invalid="ignore", divide="ignore"):
        return numpy.where(b > 0, numpy.divide(a, b), numpy.nan)


def weights(iterations, houses=HOUSES):
    """Первая строка — исходные дома, затем кратности домов в каждой выборке."""
    indices = numpy.random.default_rng(SEED).integers(houses, size=(iterations, houses))
    counts = numpy.zeros((iterations + 1, houses))
    counts[0] = 1
    numpy.add.at(counts[1:], (numpy.arange(iterations)[:, None], indices), 1)
    return counts


def interval(values):
    valid = values[1:][numpy.isfinite(values[1:])]
    estimate = float(values[0]) if numpy.isfinite(values[0]) else None
    ci = (
        numpy.quantile(valid, [0.025, 0.975]).tolist()
        if len(valid) and estimate is not None
        else None
    )
    return dict(estimate=estimate, ci=ci, undefined=len(values) - 1 - len(valid))


def davidson(counts):
    """MLE для звезды. По каждому ребру ожидаемые очки равны наблюдаемым.
    При z=1/ν ожидаемое число ничьих t удовлетворяет
    (a-t/2)(b-t/2) = z²t², где a,b — очки сторон. Общее ν подбираем
    по сумме ничьих. На разделённом ребре добавляем по полпобеды обеим сторонам.
    """
    wins, ties, losses = counts.astype(float).transpose(2, 0, 1)
    separated = (ties == 0) & ((wins == 0) ^ (losses == 0))
    wins += separated * 0.5
    losses += separated * 0.5
    a, b = wins + ties / 2, losses + ties / 2
    total = ties.sum(axis=1)
    lo, hi = numpy.zeros_like(total), numpy.full_like(total, 1e6)
    for _ in range(60):
        z = (lo + hi) / 2
        root = numpy.sqrt((a - b) ** 2 + 16 * z[:, None] ** 2 * a * b)
        expected = 4 * a * b / numpy.where(a + b > 0, a + b + root, 1)
        increase = expected.sum(axis=1) > total
        lo, hi = numpy.where(increase, z, lo), numpy.where(increase, hi, z)
    defined = (total == 0) | (numpy.minimum(wins, losses).sum(axis=1) > 0)
    nu = numpy.where(defined, numpy.where(total == 0, 0, 1 / hi), numpy.nan)
    half = numpy.where(total[:, None] == 0, 0, expected / 2)
    strength = divide(a - half, b - half)
    return numpy.where(defined[:, None] & (a > 0), strength, numpy.nan), nu


def preference(counts):
    return divide(counts[..., 0] + counts[..., 1] / 2, counts.sum(axis=-1))


def method_table(counts, samples):
    """Оси counts — дом, соперник, победа/ничья/поражение."""
    effect = preference(counts[:, 0]) - 0.5
    means = divide(samples @ numpy.nan_to_num(effect), samples @ numpy.isfinite(effect))
    totals = (samples @ counts.reshape(len(counts), -1)).reshape(len(samples), -1, 3)
    strengths, nu = davidson(totals)
    ratings = dict(
        zip(
            METHODS[: counts.shape[1] + 1],
            map(interval, [numpy.ones(len(samples)), *strengths.T]),
            strict=True,
        )
    )
    gpt = dict(zip(("wins", "ties", "losses"), counts[:, 0].sum(axis=0).tolist(), strict=True))
    return dict(gpt=gpt, effect=interval(means), strengths=ratings, nu=interval(nu)["estimate"])


def comparisons(counts, samples, offset, group_count=GROUPS):
    table = method_table(counts, samples)
    i, j = numpy.indices(counts.shape[:2])
    groups = (i + j + offset) % group_count
    table["sensitivity"] = {
        group: method_table(counts * (groups != group)[..., None], samples[:1])
        for group in range(group_count)
    }
    return table


def overall_auc(scores, labels, samples):
    """Для бинарного балла AUC — полусумма чувствительности и специфичности."""
    valid = numpy.isfinite(scores) & numpy.isfinite(labels)
    result = {}
    rates = []
    for value, name in enumerate(("FAIL", "PASS")):
        subset = valid & (scores == value)
        result[name] = dict(
            n=int(subset.sum()), good=float(labels[subset].mean()) if subset.any() else None
        )
        target = valid & (labels == value)
        rates.append(divide(samples @ (target & subset).sum(axis=1), samples @ target.sum(axis=1)))
    auc = interval((rates[0] + rates[1]) / 2)
    return dict(
        **result, auc=auc, n_auc=int(valid.sum()), supported=bool(auc["ci"] and auc["ci"][0] > 0.5)
    )


def holm(rows):
    ordered = sorted((row for row in rows if row["p"] is not None), key=lambda r: r["p"])
    adjusted = 0.0
    for i, row in enumerate(ordered):
        adjusted = max(adjusted, min(1.0, (len(ordered) - i) * row["p"]))
        row["holm"] = adjusted

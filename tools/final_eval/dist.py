"""Метрики распределений. Строка 0 — наблюдение, остальные — парный бутстрэп домов."""

import numpy

from genfacade.metrics import realism, visual


def resamples(n, repeats, seed):
    rng = numpy.random.default_rng(seed)
    draws = rng.integers(n, size=(repeats, n))
    return numpy.vstack([numpy.ones(n, int), *[numpy.bincount(row, minlength=n) for row in draws]])


def fid(cross, xx, yy, weights, other=None):
    """Точный FID через ядерную норму центрированного X Yᵀ вместо матриц 2048².

    Повторы стен сворачиваются с весами sqrt(count), ковариации делятся на N-1.
    """
    if other is None:
        other = weights
    a, b = weights > 0, other > 0
    w, v = weights[a], other[b]
    n, m = w.sum(), v.sum()
    xy = cross[numpy.ix_(a, b)]
    left = w @ xy / n
    right = xy @ v / m
    dot = left @ v / m
    centered = xy - left - right[:, None] + dot
    centered *= numpy.sqrt(w[:, None] * v / ((n - 1) * (m - 1)))
    trace = numpy.linalg.svd(centered, compute_uv=False).sum()

    def second(diag, counts, size):
        mean = counts @ diag @ counts / size**2
        return (counts @ diag.diagonal() - mean) / (size - 1)

    return max(0.0, second(xx, weights, n) + second(yy, other, m) - 2 * (dot + trace))


def kid(xx, yy, xy, w, v):
    """Математическое ожидание KID по всем парам независимых подвыборок."""

    def within(k, counts):
        size = counts.sum(axis=1)
        return (((counts @ k) * counts).sum(axis=1) - counts @ k.diagonal()) / (size * (size - 1))

    between = ((w @ xy) * v).sum(axis=1) / (w.sum(axis=1) * v.sum(axis=1))
    return within(xx, w) + within(yy, v) - 2 * between


def masks(x, y, w, v, cfg, seed):
    x, y = x.astype(float), y.astype(float)
    xx, yy, xy = x @ x.T, y @ y.T, x @ y.T
    if numpy.array_equal(x, y) and numpy.array_equal(w, v):
        distances = numpy.zeros(len(w))
    else:
        distances = numpy.array([fid(xy, xx, yy, a, b) for a, b in zip(w, v, strict=True)])
    kernels = [(1 + g / x.shape[1]) ** 3 for g in (xx, yy, xy)]
    rng = numpy.random.default_rng(seed)
    size = visual.subset_size(min(len(x), len(y)), cfg)

    def draw(n):
        return numpy.array([rng.permutation(n) < size for _ in range(cfg.kid_subsets)], float)

    spread = kid(*kernels, draw(len(x)), draw(len(y))).std()
    return distances, kid(*kernels, w, v), spread


def classification(x, y, groups, other, w, v, *, pooled=False):
    hits = realism.group_hits(x, y, groups, other, pooled=pooled)
    return (w @ hits[: len(x)] / w.sum(axis=1) + v @ hits[len(x) :] / v.sum(axis=1)) / 2


def controls(x, y, groups, other, w, v, cfg, seed):
    """На разных половинах число стен различно. Балансируем до 1-NN."""
    rng = numpy.random.default_rng(seed)
    n = min(len(x), len(y))
    results = []
    for _ in range(cfg.subsets):
        a, b = rng.choice(len(x), n, replace=False), rng.choice(len(y), n, replace=False)
        results.append(classification(x[a], y[b], groups[a], other[b], w[:, a], v[:, b]))
    return numpy.mean(results, axis=0)

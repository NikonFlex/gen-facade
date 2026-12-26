"""CPU-only independent descriptive metrics, no fitted normalisation on exam."""

import numpy


def root(c):
    d, u = numpy.linalg.eigh((c + c.T) / 2)
    return (u * numpy.sqrt(d.clip(min=0))) @ u.T


def ffd(x, y):
    a = numpy.cov(x.T)
    b = numpy.cov(y.T)
    m = root(a)
    bias = ((x.mean(0) - y.mean(0)) ** 2).sum()
    return float(max(0, bias + numpy.trace(a + b - 2 * root(m @ b @ m))))


def hits(logits, k):
    delta = logits - numpy.diag(logits)[:, None]
    tie = (abs(delta) <= 1e-6).sum(axis=1)
    above = (delta > 1e-6).sum(axis=1)
    return ((k - above) / tie).clip(0, 1)


def paired(a, b=None):
    v = numpy.asarray(a, dtype=float)
    if b is not None:
        v = v - numpy.asarray(b)
    if not len(v):
        return None
    ids = numpy.random.default_rng(863).integers(len(v), size=(10000, len(v)))
    lo, hi = numpy.quantile(v[ids].mean(1), [0.025, 0.975])
    return dict(
        n=len(v),
        mean=float(v.mean()),
        lo=float(lo),
        hi=float(hi),
        plus=int((v > 1e-10).sum()),
        minus=int((v < -1e-10).sum()),
        ties=int((abs(v) <= 1e-10).sum()),
    )


def probe(y, o):
    def chunks(v):
        return numpy.asarray(v).reshape(-1, 8).mean(1)

    d = abs(numpy.array(y["dimensions"]) - o["dimensions"])
    values = {k: chunks(numpy.array(y[k]) == o[k]) for k in ("form", "label", "corners")}
    values.update(perimeter=chunks(d[:, 0]), length=chunks(d[:, 1:].mean(1)))
    return values


def f1(target, pred):
    a, b = numpy.array(target), numpy.array(pred)
    vals = [
        2 * ((a == i) & (b == i)).sum() / max(1, (a == i).sum() + (b == i).sum()) for i in range(6)
    ]
    return float(numpy.mean(vals))


def retrieval(logits):
    return {f"r{k}": numpy.mean([hits(numpy.array(s), k) for s in logits], 0) for k in (1, 5)}

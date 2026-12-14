"""Парный бутстрэп по домам для realtest. Одна строка весов — один повтор.

Для 1-NN и шаров повторно выбираем результаты стен вместе с домами после классификации.
Иначе копия стены стала бы её ближайшим соседом. Эталон и его масштаб фиксированы.
"""

import numpy

from genfacade import guidelines
from genfacade.config import Config
from genfacade.metrics import measures, realism
from genfacade.schema import FacadeSheet


def weights(n: int, cfg: Config) -> numpy.ndarray:
    rng = numpy.random.default_rng(cfg.metrics.seed)
    return rng.multinomial(n, numpy.full(n, 1 / n), size=cfg.metrics.realtest.bootstrap)


def interval(draws: numpy.ndarray) -> list[float] | None:
    values = draws[numpy.isfinite(draws)]
    return numpy.percentile(values, [2.5, 97.5]).round(4).tolist() if len(values) else None


def ratio(w: numpy.ndarray, hits, counts) -> numpy.ndarray:
    with numpy.errstate(invalid="ignore", divide="ignore"):
        return (w @ numpy.asarray(hits)) / (w @ numpy.asarray(counts))


def average(w: numpy.ndarray, values: list) -> list[float] | None:
    x = numpy.asarray(values, dtype=float)
    present = numpy.isfinite(x)
    if present.sum() < 2:
        return None
    return interval(ratio(w, numpy.nan_to_num(x), present.astype(int)))


def rules(w: numpy.ndarray, sheets: list[FacadeSheet], cfg: Config) -> list[float] | None:
    columns = []
    for _, cases in guidelines.metric_cases(sheets, cfg):
        if any(cases):
            columns.append(ratio(w, list(map(sum, cases)), list(map(len, cases))))
    if not columns:
        return None
    return _mean_interval(columns)


def _mean_interval(columns) -> list[float] | None:
    with numpy.errstate(invalid="ignore"):
        return interval(numpy.nansum(columns, axis=0) / numpy.isfinite(columns).sum(axis=0))


def structure(w: numpy.ndarray, sheets: list[FacadeSheet], reference: dict, cfg: Config):
    """Пересчитываем квантили метода на каждой выборке целых домов."""
    by_house = [measures.structure([s]) for s in sheets]
    points = cfg.metrics.quantile_points
    q = (numpy.arange(points) + 0.5) / points
    distances = []
    for name, target in reference.items():
        values = [house[name] for house in by_house]
        if not target or not any(values):
            continue
        x = numpy.concatenate(values)
        indices = numpy.repeat(numpy.arange(len(values)), list(map(len, values)))
        expected = numpy.quantile(target, q)
        scale = realism.reference_scale(numpy.asarray(target))
        distances.append([numpy.abs(numpy.quantile(data, q) - expected).mean() / scale
                          if len(data := numpy.repeat(x, row[indices])) else numpy.nan
                          for row in w])
    if not distances:
        return None
    return _mean_interval(distances)


def _owners(sheets: list[FacadeSheet | None]) -> numpy.ndarray:
    return numpy.repeat(numpy.arange(len(sheets)), [len(s.facades) if s else 0 for s in sheets])


def wall_intervals(w: numpy.ndarray, ours: list[FacadeSheet | None],
                   targets: list[FacadeSheet | None], cfg: Config) -> dict:
    settings, seed = cfg.metrics.realism, cfg.metrics.seed
    x, y = [realism.walls([s for s in group if s is not None], settings)
            for group in (ours, targets)]
    out: dict = {"c2st": None, "density": None, "coverage": None}
    if not len(x) or not len(y):
        return out
    a, b = realism.standardized(x, y)
    left, right = _owners(ours), _owners(targets)
    owners = numpy.concatenate([left, right])
    if min(len(x), len(y)) >= 2:
        rng = numpy.random.default_rng(seed)
        trials = realism.classification_trials(a, b, rng, settings.subsets)
        out["c2st"] = _pooled(w, ((owners[pick], hits) for pick, hits in trials))
    if len(y) > settings.k:
        trials_dc = list(realism.coverage_trials(a, b, settings, numpy.random.default_rng(seed)))
        out["density"] = _pooled(w, ((left[p], m.sum(axis=1) / settings.k) for p, m in trials_dc))
        out["coverage"] = _pooled(w, ((right, m.any(axis=0)) for _, m in trials_dc))
    return out


def _pooled(w: numpy.ndarray, trials):
    hits, counts = numpy.zeros((2, w.shape[1]))
    for owners, values in trials:
        hits += numpy.bincount(owners, weights=values, minlength=len(hits))
        counts += numpy.bincount(owners, minlength=len(hits))
    return interval(ratio(w, hits, counts))

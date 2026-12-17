"""Согласие с замороженным профилем FacadeBench на листах, парах и методах."""

from collections import Counter, defaultdict
from functools import lru_cache

import numpy

from facadebench import CHECKS, Status, floors, geometry, requirements
from facadebench.report import PROFILE
from genfacade.metrics import human_study, panel_stats

FROZEN = "facadebench/0.2.1"
# В 0.2.1 уклон и покрытие этажей всегда численные, даже при FAIL.
VERDICTS = {c.id for c in (*requirements.CHECKS, *geometry.CHECKS, floors.POSITIONS)}
VERDICTS.add("zone_geometry")
BINARY = {Status.PASS: 1.0, Status.FAIL: 0.0}


def _decode(outcome, numeric):
    if outcome is None:
        return numpy.nan, "missing"
    status = Status(outcome["status"])
    if status in (Status.UNKNOWN, Status.NOT_APPLICABLE):
        return numpy.nan, status.value
    if not numeric:
        return BINARY[status], None
    value = outcome.get("value")
    if isinstance(value, (int, float)) and numpy.isfinite(value):
        return float(value), None
    return numpy.nan, "no_value"


def _column(grid, key):
    outcomes = [
        None if report is None else report["checks"].get(key) if key else report
        for row in grid
        for report in row
    ]
    numeric = key is not None and key not in VERDICTS
    values, reasons = zip(*(_decode(x, numeric) for x in outcomes), strict=True)
    shape = (len(grid), len(grid[0]))
    return numpy.array(values).reshape(shape), Counter(r for r in reasons if r), numeric


def _permutations(columns, values, rounds):
    columns = numpy.asarray(columns)
    ranks = numpy.asarray(values)
    # Один и тот же порядок при одной маске доступности, независимо от порядка строк.
    rng = numpy.random.default_rng(panel_stats.SEED)
    permuted = numpy.empty((rounds, len(ranks)))
    variable = False
    for col in numpy.unique(columns):
        index = numpy.flatnonzero(columns == col)
        variable |= bool(numpy.ptp(ranks[index]))
        permuted[:, index] = rng.permuted(
            numpy.broadcast_to(ranks[index], (rounds, len(index))), axis=1
        )
    return permuted if variable else None


def _p_value(rho, null):
    if null is None:
        return None
    return (1 + int((abs(null) >= abs(rho) - 1e-12).sum())) / (1 + len(null))


def _test(x, y, permute):
    mask = numpy.isfinite(x) & numpy.isfinite(y)
    result: dict = dict(n=int(mask.sum()), rho=None, p=None, holm=None)
    if not mask.any() or not numpy.ptp(x[mask]) or not numpy.ptp(y[mask]):
        return result, None
    a, b = human_study._ranks(x[mask]), human_study._ranks(y[mask])
    a -= a.mean()
    b -= b.mean()
    a /= numpy.linalg.norm(a) * numpy.linalg.norm(b)
    rho = float(a @ b)
    permuted = permute(tuple(numpy.where(mask)[1]), tuple(b))
    null = None if permuted is None else numpy.einsum("ij,j->i", permuted, a)
    result.update(rho=rho, p=_p_value(rho, null))
    return result, null


def _descending(methods, values):
    if not values or None in values:
        return None
    return dict(zip(methods, human_study._ranks(-numpy.array(values)).tolist(), strict=True))


def _method_ranks(x, strengths):
    common = numpy.isfinite(x).all(axis=1)
    means = x[common].mean(axis=0).tolist() if common.any() else []
    values = [row["estimate"] for row in strengths.values()]
    rho, p = human_study.spearman(values, means) if means and None not in values else (None, None)
    return dict(
        n=int(common.sum()),
        means=dict(zip(strengths, means, strict=False)),
        ranks=_descending(strengths, means),
        strength_ranks=_descending(strengths, values),
        rho=rho,
        p=p,
        holm=None,
    )


def _median(info):
    defined = [(row["rho"], null) for row, null in info if row["rho"] is not None]
    result: dict = dict(count=len(defined), median=None, p=None, holm=None)
    if defined:
        observed = float(numpy.median([abs(r) for r, _ in defined]))
        # При неизменных долях внутри каждой страты строка остаётся константой.
        nulls = [abs(n) if n is not None else abs(r) for r, n in defined]
        if any(n is not None for _, n in defined):
            null = numpy.median(numpy.broadcast_arrays(*nulls), axis=0)
            result["p"] = _p_value(observed, null)
        result["median"] = observed
    return result


def _group(columns, preferences, permute):
    status = []
    info = {}
    for key, (x, numeric) in columns.items():
        delta = x[:, 1:] - x[:, :1]
        if numeric:
            info[key] = _test(delta, preferences, permute)
        else:
            status.append(delta)
    result = {}
    tests = []
    if status:
        common = numpy.isfinite(status).sum(axis=0)
        delta = panel_stats.divide(numpy.nansum(status, axis=0), common)
        result["status"], _ = _test(delta, preferences, permute)
        tests.append(result["status"])
    if info:
        result["rows"] = {key: row for key, (row, _) in info.items()}
        result["info"] = _median(info.values())
        tests.extend([result["info"], *result["rows"].values()])
    return result, tests


def _sheet_row(column, targets, permute):
    x, missing, _ = column
    rates, labels, _ = targets
    row, _ = _test(x, rates, permute)
    without = int((numpy.isfinite(x) & ~numpy.isfinite(rates)).sum())
    if without:
        missing["no_votes"] = without
    mask = numpy.isfinite(x) & numpy.isfinite(labels)
    row.update(
        missing=missing,
        n_auc=int(mask.sum()),
        auc=human_study.roc_auc(x[mask], labels[mask]),
        missing_auc=dict(missing, no_majority=row["n"] - int(mask.sum())),
    )
    return row


def tables(grid, targets, strengths, samples):
    if (
        PROFILE != FROZEN
        or len(CHECKS) != 47
        or any(r is not None and r["profile"] != PROFILE for line in grid for r in line)
    ):
        raise human_study.StudyError("Нужен профиль FacadeBench 0.2.1")

    @lru_cache(maxsize=2)
    def permute(columns, values):
        return _permutations(columns, values, len(samples) - 1)

    _, labels, preferences = targets
    scores, missing, _ = _column(grid, None)
    overall = panel_stats.overall_auc(scores, labels, samples)
    missing["no_majority"] = int((numpy.isfinite(scores) & ~numpy.isfinite(labels)).sum())
    overall["missing"] = missing
    rows, ranks, groups = {}, {}, {}
    columns = defaultdict(dict)
    for check in CHECKS:
        column = _column(grid, check.id)
        x, _, numeric = column
        rows[check.id] = _sheet_row(column, targets, permute)
        ranks[check.id] = _method_ranks(
            numpy.where(numpy.isfinite(targets[0]), x, numpy.nan), strengths
        )
        columns[check.group][check.id] = (x, numeric)
    tests = list(rows.values())
    for group, values in columns.items():
        groups[group], group_tests = _group(values, preferences, permute)
        tests.extend(group_tests)
    methods = list(strengths)
    keep = [i for i, method in enumerate(methods) if method != "raster"]
    result = dict(overall=overall, rows=rows, method_ranks=ranks, groups=groups, tests=tests)
    result["non-raster"] = panel_stats.overall_auc(scores[:, keep], labels[:, keep], samples)
    result["within_method"] = {
        method: panel_stats.overall_auc(scores[:, [i]], labels[:, [i]], samples)
        for i, method in enumerate(methods)
    }
    return result

"""Empirical comparison with a reference population selected by the caller."""

from bisect import bisect_left, bisect_right
from functools import partial

from .adapters import load
from .core import Check, Context, Issue, Outcome, Status, Task
from .layout import CHECKS


def _rank(context, check, values):
    observed = check.compute(context)
    if observed.status != Status.INFO:
        return observed
    if not values:
        return Outcome(Status.UNKNOWN, issues=(Issue("Нет наблюдений в выборке сравнения"),))
    x = observed.value
    rank = 50 * (bisect_left(values, x) + bisect_right(values, x)) / len(values)
    return Outcome(Status.INFO, rank)


def reference_checks(sources, *, name: str) -> tuple[Check, ...]:
    """Fit mid-rank percentiles. Pass only independent training examples."""
    distributions = {c.id: [] for c in CHECKS}
    count = 0
    for source in sources:
        ctx = Context(load(source), Task())
        count += 1
        for c in CHECKS:
            item = c.compute(ctx)
            if item.status == Status.INFO:
                distributions[c.id].append(item.value)
    if not count:
        raise ValueError("Нужен непустой набор сравнения")
    checks = []
    for c in CHECKS:
        values = sorted(distributions[c.id])
        checks.append(
            Check(
                c.id + "_percentile",
                "reference",
                f"{c.title} · {name} (n={len(values)}/{count})",
                "перцентиль",
                partial(_rank, check=c, values=values),
            )
        )
    return tuple(checks)

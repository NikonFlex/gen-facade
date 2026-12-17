"""Empirical comparison with a reference population selected by the caller."""

from bisect import bisect_left, bisect_right
from functools import partial

from . import appearance, distribution, layout
from .adapters import load
from .core import Check, Context, Issue, Outcome, Status, Task
from .report import CURRENT, LEGACY, validate_profile


def _rank(context, check, values):
    observed = check.compute(context)
    if observed.status != Status.INFO:
        return observed
    if not values:
        return Outcome(Status.UNKNOWN, issues=(Issue("Нет наблюдений в выборке сравнения"),))
    x = observed.value
    rank = 50 * (bisect_left(values, x) + bisect_right(values, x)) / len(values)
    return Outcome(Status.INFO, rank)


def reference_checks(sources, *, name: str, profile=CURRENT) -> tuple[Check, ...]:
    """Fit mid-rank percentiles. Pass only independent training examples."""
    validate_profile(profile, Task())
    metrics = layout.CHECKS
    if profile != LEGACY:
        metrics += distribution.CHECKS + appearance.CHECKS
    distributions = {c.id: [] for c in metrics}
    count = 0
    for source in sources:
        ctx = Context(load(source), Task())
        count += 1
        for c in metrics:
            item = c.compute(ctx)
            if item.status == Status.INFO:
                distributions[c.id].append(item.value)
    if not count:
        raise ValueError("Нужен непустой набор сравнения")
    checks = []
    for c in metrics:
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

"""Public API of GenFacade Bench. No model or generator required."""

from . import appearance, contextual, distribution, floors, geometry, layout, requirements
from .adapters import load, task_from_sheet
from .core import Check, Context, Element, House, Issue, Opening, Outcome, Status, Task, Wall, Zone
from .reference import reference_checks
from .report import CURRENT, LEGACY, Report, validate_profile

__all__ = [
    "CHECKS",
    "Check",
    "Context",
    "Element",
    "House",
    "Issue",
    "Opening",
    "Outcome",
    "Report",
    "Status",
    "Task",
    "Wall",
    "Zone",
    "evaluate",
    "load",
    "reference_checks",
    "task_from_sheet",
]

LEGACY_CHECKS = requirements.CHECKS + geometry.CHECKS + layout.CHECKS + contextual.CHECKS


def _checks(task):
    return LEGACY_CHECKS + floors.checks(task) + distribution.CHECKS + appearance.CHECKS


CHECKS = _checks(Task())


def evaluate(source, *, task=None, metrics=None, extra=(), profile=CURRENT) -> Report:
    """Evaluate one annotated building. Selector names are metric IDs or group names."""
    ctx = Context(
        load(source),
        Task.model_validate({} if task is None else task),
        slope_windows=profile == CURRENT,
    )
    validate_profile(profile, ctx.task)
    base = LEGACY_CHECKS if profile == LEGACY else _checks(ctx.task)
    definitions = (*base, *extra)
    ids = {c.id for c in definitions}
    groups = {c.group for c in definitions}
    if len(ids) != len(definitions) or ids & groups:
        raise ValueError("ID метрики должны быть уникальны и отличаться от имён групп")
    if metrics is not None:
        selected = {metrics} if isinstance(metrics, str) else set(metrics)
        if not selected or selected - ids - groups:
            raise ValueError(f"Пустой выбор или нет метрик {sorted(selected - ids - groups)}")
        definitions = tuple(c for c in definitions if c.id in selected or c.group in selected)
    complete = all(c in definitions for c in base)
    return Report(
        ctx,
        definitions,
        {c.id: c.compute(ctx) for c in definitions},
        complete,
        f"facadebench/{profile}",
    )

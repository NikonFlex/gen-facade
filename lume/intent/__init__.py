"""Ярус 3: извлечение намерения и параметров здания из текста."""

from lume.contracts import HouseSpec, PlanIR
from lume.intent.models import (
    Action,
    BoundClause,
    BriefOptions,
    Clause,
    IntentContext,
    IntentRefusal,
    OverrideField,
    ParsedBrief,
    Reason,
    ResolvedIntent,
    Side,
    Size,
    Target,
    WarningCode,
)
from lume.intent.parse import parse_brief
from lume.intent.resolve import resolve_house_spec


def parse_brief_stub(brief: str, plan: PlanIR) -> HouseSpec:
    """Контрактная заглушка разбора текстового описания дома."""
    raise NotImplementedError(f"parse_brief_stub awaiting intent ({len(brief)}ch, {plan.plan_id})")


__all__ = [
    "Action",
    "BriefOptions",
    "IntentContext",
    "IntentRefusal",
    "ParsedBrief",
    "Reason",
    "ResolvedIntent",
    "Side",
    "Target",
    "WarningCode",
    "BoundClause",
    "Clause",
    "Size",
    "OverrideField",
    "parse_brief_stub",
    "parse_brief",
    "resolve_house_spec",
]

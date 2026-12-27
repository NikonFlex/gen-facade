"""Ярус 3: извлечение намерения и параметров здания из текста."""

from lume.contracts import HouseSpec, PlanIR


def parse_brief_stub(brief: str, plan: PlanIR) -> HouseSpec:
    """Контрактная заглушка разбора текстового описания дома."""
    raise NotImplementedError(f"parse_brief_stub awaiting intent ({len(brief)}ch, {plan.plan_id})")


__all__ = ["parse_brief_stub"]

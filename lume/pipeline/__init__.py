"""Ярус 4: сквозная оркестрация шагов построения фасадов."""

from lume.contracts import GenerationResult, PlanIR, Rng, SiteIR


def generate_portfolio_stub(
    plan: PlanIR, site: SiteIR, brief: str, rng: Rng
) -> GenerationResult:
    """Контрактная заглушка сквозного конвейера генерации портфеля."""
    tag = f"{plan.plan_id}|{site.site_id}|{len(brief)}|{type(rng).__name__}"
    raise NotImplementedError(f"generate_portfolio_stub awaiting pipeline ({tag})")


__all__ = ["generate_portfolio_stub"]

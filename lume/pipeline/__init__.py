"""Ярус 4: сквозная оркестрация шагов построения фасадов."""

from lume.contracts import GenerationResult, PlanIR, Rng, SiteIR

from .generation import GenerationRequest, Inpainting, Lighting, Portfolio, ProviderMode
from .run import generate_portfolio
from .training import run_portfolio_rest_em, train_sft


def generate_portfolio_stub(
    plan: PlanIR, site: SiteIR, brief: str, rng: Rng
) -> GenerationResult:
    """Контрактная заглушка сквозного конвейера генерации портфеля."""
    tag = f"{plan.plan_id}|{site.site_id}|{len(brief)}|{type(rng).__name__}"
    raise NotImplementedError(f"generate_portfolio_stub awaiting pipeline ({tag})")


__all__ = [
    "generate_portfolio_stub",
    "generate_portfolio",
    "GenerationRequest",
    "Inpainting",
    "Lighting",
    "Portfolio",
    "ProviderMode",
    "train_sft",
    "run_portfolio_rest_em",
]

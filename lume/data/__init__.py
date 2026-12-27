"""Ярус 3: подготовка, загрузка и валидация наборов данных."""

from lume.contracts import PlanIR, Rng


def synthesize_case_stub(case_seed: int, rng: Rng) -> PlanIR:
    """Контрактная заглушка синтеза учебного примера плана."""
    raise NotImplementedError(
        f"synthesize_case_stub awaiting dataset ({case_seed}, {type(rng).__name__})"
    )


__all__ = ["synthesize_case_stub"]

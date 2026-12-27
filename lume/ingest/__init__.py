"""Ярус 2: разбор и нормализация входных планов зданий."""

from lume.contracts import PlanIR


def ingest_plan_stub(raw_payload: bytes) -> PlanIR:
    """Контрактная заглушка декодирования плана здания."""
    raise NotImplementedError(f"ingest_plan_stub awaiting Wave 1 ({len(raw_payload)}B)")


__all__ = ["ingest_plan_stub"]

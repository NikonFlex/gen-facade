"""Ярус 2: базовое ядро расчёта метрик качества фасадов."""

from lume.contracts import FacadeSheet


def score_sheet_stub(sheet: FacadeSheet) -> dict[str, float]:
    """Контрактная заглушка расчёта метрик листа фасадов."""
    raise NotImplementedError(f"score_sheet_stub awaiting metrics wave ({sheet.sheet_id})")


__all__ = ["score_sheet_stub"]

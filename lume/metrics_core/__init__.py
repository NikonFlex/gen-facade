"""Ярус 2: базовое ядро расчёта метрик качества фасадов."""

from lume.contracts import FacadeSheet
from lume.metrics_core.layout import WindowSample, break_horizon, jitter_axes
from lume.metrics_core.score import (
    RoomTarget,
    SheetScore,
    physical_reaction,
    score_sheet,
    slot_flux_ulx,
    total_flux_ulx,
)


def score_sheet_stub(sheet: FacadeSheet) -> dict[str, float]:
    """Контрактная заглушка расчёта метрик листа фасадов."""
    raise NotImplementedError(f"score_sheet_stub awaiting metrics wave ({sheet.sheet_id})")


__all__ = [
    "score_sheet_stub",
    "WindowSample",
    "break_horizon",
    "jitter_axes",
    "RoomTarget",
    "SheetScore",
    "physical_reaction",
    "score_sheet",
    "slot_flux_ulx",
    "total_flux_ulx",
]

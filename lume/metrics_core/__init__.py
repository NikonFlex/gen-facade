"""Ярус 2: базовое ядро расчёта метрик качества фасадов."""

from dataclasses import dataclass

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

from .alignment import BriefStyleAlignmentMetrics, alignment
from .consistency import PlanConsistencyMetrics, consistency
from .harmony import HarmonyCompositionMetrics, harmony
from .inputs import MetricsEvaluationInput
from .novelty import PhysicsNoveltyMetrics, house_signature, novelty
from .rules import GeometryRulesMetrics, geometry_rules


@dataclass(frozen=True, slots=True)
class FiveGroupMetricsReport:
    geometry: GeometryRulesMetrics
    consistency: PlanConsistencyMetrics
    alignment: BriefStyleAlignmentMetrics
    harmony: HarmonyCompositionMetrics
    novelty: PhysicsNoveltyMetrics


def evaluate_five_metric_groups(data: MetricsEvaluationInput) -> FiveGroupMetricsReport:
    return FiveGroupMetricsReport(
        geometry_rules(data), consistency(data), alignment(data), harmony(data), novelty(data)
    )


def score_sheet_stub(sheet: FacadeSheet) -> dict[str, float]:
    """Контрактная заглушка расчёта метрик листа фасадов."""
    raise NotImplementedError(f"score_sheet_stub awaiting metrics wave ({sheet.sheet_id})")


__all__ = [
    "MetricsEvaluationInput",
    "FiveGroupMetricsReport",
    "evaluate_five_metric_groups",
    "house_signature",
    "GeometryRulesMetrics",
    "PlanConsistencyMetrics",
    "BriefStyleAlignmentMetrics",
    "HarmonyCompositionMetrics",
    "PhysicsNoveltyMetrics",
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

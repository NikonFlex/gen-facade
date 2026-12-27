"""Структурный Жаккар без идентификаторов домов и проёмов."""

from dataclasses import dataclass
from itertools import combinations
from statistics import mean

from lume.contracts import PlanIR

from .inputs import MetricsEvaluationInput, Signature
from .score import score_sheet


@dataclass(frozen=True, slots=True)
class PhysicsNoveltyMetrics:
    light_privacy_full: bool
    total_flux_ulx: int
    portfolio_diversity_score: float
    nearest_train_distance: float
    memorization_free: bool


def house_signature(plan: PlanIR) -> Signature:
    wings = {w.wing_id: (w.full_storeys, w.eave_height_m, w.has_attic) for w in plan.wings}
    walls = {w.wall_id: (w.start, w.end, *wings[w.wing_id]) for w in plan.walls}
    tokens = {
        (*walls[o.wall_id], o.offset_m, o.width_m, o.sill_m, o.height_m, o.is_main_entrance)
        for o in plan.openings
    }
    return frozenset((*walls.values(), *tokens))


def _distance(left: Signature, right: Signature) -> float:
    return len(left ^ right) / max(1, len(left | right))


def novelty(data: MetricsEvaluationInput) -> PhysicsNoveltyMetrics:
    current = house_signature(data.plan)
    # Без TRAIN нельзя подтвердить отсутствие копии. Нижняя граница расстояния равна нулю.
    nearest = min((_distance(current, t) for t in data.train_signatures), default=0.0)
    pairs = combinations(map(house_signature, data.portfolio), 2)
    distances = [_distance(a, b) for a, b in pairs]
    score = (
        score_sheet(data.sheet, data.rays, data.samples, data.targets)
        if data.rays is not None
        else None
    )
    return PhysicsNoveltyMetrics(
        bool(score and data.targets and score.full),
        score.flux_ulx if score else 0,
        mean(distances) if distances else 0.0,
        nearest,
        nearest > 1e-6,
    )

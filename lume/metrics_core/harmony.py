"""OKLCH и композиция по метрическим прямоугольникам окон."""

from dataclasses import dataclass
from itertools import combinations
from statistics import mean

import numpy

from lume import contracts

from .inputs import MetricsEvaluationInput
from .layout import Layout, axis_offsets, horizon_error


@dataclass(frozen=True, slots=True)
class HarmonyCompositionMetrics:
    palette_60_30_10_exact: bool
    wall_trim_delta_l: float
    wall_roof_delta_l: float
    oklch_harmony_score: float
    glazing_to_wall_ratio: float
    mirror_symmetry_score: float
    axis_alignment_error_m: float
    horizon_alignment_error_m: float
    svd_rank1_ratio: float


def _hue(a: contracts.OklchColor, b: contracts.OklchColor) -> float:
    angle = abs((a.hue_deg - b.hue_deg + 180) % 360 - 180)
    return (
        min(abs(angle - x) for x in (0, 30, 120, 180)) / 45
        if min(a.chroma, b.chroma) > 0.01
        else 0.0
    )


def _colors(data: MetricsEvaluationInput) -> tuple[bool, float, float, float]:
    p = data.spec.palette
    exact = (p.primary_pct, p.secondary_pct, p.accent_pct) == (60, 30, 10)
    wall, roof = p.primary_color, data.details.roof_color
    trims = [
        d.frame_color if d.trim_kind is contracts.TrimKind.NONE else d.trim_color
        for d in data.details.opening_details
    ] or [p.accent_color]
    dt = mean(abs(wall.lightness - t.lightness) for t in trims)
    dr = abs(wall.lightness - roof.lightness)
    colors = {wall, roof, p.secondary_color, p.accent_color, *trims}
    hue = mean([_hue(a, b) for a, b in combinations(colors, 2)] or [0.0])
    contrast = (min(1.0, dt / 0.08) + min(1.0, dr / 0.08)) / 2
    chroma = max(c.chroma for c in colors)
    score = (0.8 * contrast + 0.1 * exact + 0.1 * (1 - hue)) / (1 + max(0, chroma - 0.28) * 5)
    return exact, dt, dr, score


def _rank(row: Layout) -> float:
    """Матрица этаж × ось, в ячейке площадь окна."""
    columns = sorted({round(w.center, 6) for w in row})
    floors = sorted({w.storey for w in row})
    matrix = numpy.zeros((len(floors), len(columns)))
    for w in row:
        matrix[floors.index(w.storey), columns.index(round(w.center, 6))] += (
            w.opening.width_m * w.opening.height_m
        )
    energy = numpy.linalg.svd(matrix, compute_uv=False) ** 2
    return float(energy[0] / energy.sum())


def harmony(data: MetricsEvaluationInput) -> HarmonyCompositionMetrics:
    windows = data.windows()
    walls = data.sheet.walls_2d
    area = sum(w.width_m * w.height_m for w in walls)
    glass = sum(s.opening.width_m * s.opening.height_m for s in windows)
    ranks = []
    matches = 0
    for wall in walls:
        row = tuple(s for s in windows if s.opening.wall_id == wall.wall_id)
        if row:
            ranks.append(_rank(row))
        matches += sum(
            any(
                a.storey == b.storey
                and abs(a.center + b.center - wall.width_m) < 1e-8
                and a.opening.height_m == b.opening.height_m
                and a.opening.width_m == b.opening.width_m
                and a.opening.sill_m == b.opening.sill_m
                for b in row
            )
            for a in row
        )
    return HarmonyCompositionMetrics(
        *_colors(data),
        glass / area if area else 0.0,
        matches / max(1, len(windows)),
        max(axis_offsets(windows).values(), default=0.0),
        horizon_error(windows) or 0.0,
        mean(ranks) if ranks else 0.0,
    )

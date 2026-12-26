"""Бейзлайны сравнения для блока 1 gf#863 (SVD Eurographics 2026, агрегаты, растр)."""

import math
from typing import Any

import numpy

from .fgw import FLOOR_HEIGHT_M, OVAL_SHAPE_ALIAS, SHAPE_AREA_FACTOR, OpeningShape, distance

RASTER_SIZE = 256
SVD_K_MAX = 25


def _area_of_window(win: dict[str, Any]) -> float:
    key = str(win.get("shape") or OpeningShape.RECT.value).lower()
    if key == OVAL_SHAPE_ALIAS:
        key = OpeningShape.ROUND.value
    try:
        shape = OpeningShape(key)
    except ValueError:
        shape = OpeningShape.RECT
    return (
        max(0.0, float(win.get("w", 0.0)))
        * max(0.0, float(win.get("h", 0.0)))
        * SHAPE_AREA_FACTOR[shape]
    )


def window_count(walls: list[dict[str, Any]]) -> int:
    """Суммарное число окон на всех стенах дома."""
    return sum(len(w.get("windows", [])) for w in walls)


def glazing_ratio(walls: list[dict[str, Any]]) -> float:
    """Отношение суммарной площади окон к площади всех стен."""
    wall_area = sum(
        max(0.0, float(w.get("length", 0.0))) * max(1, int(w.get("floors", 1))) * FLOOR_HEIGHT_M
        for w in walls
    )
    if wall_area <= 1e-12:
        return 0.0
    win_area = sum(_area_of_window(win) for w in walls for win in w.get("windows", []))
    return float(win_area / wall_area)


def rasterize_windows(walls: list[dict[str, Any]], size: int = RASTER_SIZE) -> numpy.ndarray:
    """Растеризует все стены горизонтальной лентой в бинарную маску окон size×size."""
    mask = numpy.zeros((size, size), dtype=numpy.float64)
    if not walls:
        return mask
    total_len = sum(max(0.0, float(w.get("length", 0.0))) for w in walls)
    max_h = max(max(1, int(w.get("floors", 1))) * FLOOR_HEIGHT_M for w in walls)
    if total_len <= 1e-12 or max_h <= 1e-12:
        return mask
    scale = (size - 1) / max(total_len, max_h)
    offset_x = 0.0
    for wall in walls:
        w_len = max(0.0, float(wall.get("length", 0.0)))
        for win in wall.get("windows", []):
            x0 = int(math.floor((offset_x + float(win.get("x", 0.0))) * scale))
            x1 = int(
                math.ceil((offset_x + float(win.get("x", 0.0)) + float(win.get("w", 0.0))) * scale)
            )
            y0 = int(math.floor(float(win.get("y", 0.0)) * scale))
            y1 = int(math.ceil((float(win.get("y", 0.0)) + float(win.get("h", 0.0))) * scale))
            x0, x1 = max(0, x0), min(size, max(x0 + 1, x1))
            y0, y1 = max(0, y0), min(size, max(y0 + 1, y1))
            r0, r1 = size - y1, size - y0
            mask[r0:r1, x0:x1] = 1.0
        offset_x += w_len
    return mask


def svd_regularity(
    walls: list[dict[str, Any]],
    *,
    mask: numpy.ndarray | None = None,
    k_max: int = SVD_K_MAX,
) -> float:
    """Замкнутая форма SVD-метрики (Beyond Segmentation, Eurographics 2026, K=25)."""
    arr = rasterize_windows(walls) if mask is None else mask
    if not numpy.any(arr):
        return 0.0
    s = numpy.linalg.svd(arr, compute_uv=False)
    denom = float(arr.shape[0] * arr.shape[1])
    return float(sum(min(i, k_max) * float(v) * float(v) for i, v in enumerate(s)) / denom)


def raster_l1(
    walls_a: list[dict[str, Any]],
    walls_b: list[dict[str, Any]],
    *,
    mask_a: numpy.ndarray | None = None,
    mask_b: numpy.ndarray | None = None,
) -> float:
    """L1-разность бинарных масок окон при фиксированном разрешении RASTER_SIZE."""
    ma = rasterize_windows(walls_a) if mask_a is None else mask_a
    mb = rasterize_windows(walls_b) if mask_b is None else mask_b
    return float(numpy.mean(numpy.abs(ma - mb)))


def raster_iou_dist(
    mask_a: numpy.ndarray,
    mask_b: numpy.ndarray,
) -> float:
    """Диагностическое расстояние 1 - IoU (0 для двух пустых масок)."""
    inter = float(numpy.sum((mask_a > 0.5) & (mask_b > 0.5)))
    union = float(numpy.sum((mask_a > 0.5) | (mask_b > 0.5)))
    if union <= 0.0:
        return 0.0
    return float(1.0 - inter / union)


def all_metrics(
    walls_orig: list[dict[str, Any]],
    walls_mod: list[dict[str, Any]],
    *,
    svd_orig: float | None = None,
    mask_orig: numpy.ndarray | None = None,
) -> dict[str, float]:
    """Считает 5 сравнительных метрик + исходный SVD регулярности для пары (orig, mod)."""
    m_orig = rasterize_windows(walls_orig) if mask_orig is None else mask_orig
    m_mod = rasterize_windows(walls_mod)
    s_orig = svd_regularity(walls_orig, mask=m_orig) if svd_orig is None else float(svd_orig)
    s_mod = svd_regularity(walls_mod, mask=m_mod)
    return {
        "fgw": float(distance(walls_orig, walls_mod)),
        "svd_raw": float(s_mod),
        "svd_abs_diff": float(abs(s_mod - s_orig)),
        "window_count_diff": float(abs(window_count(walls_mod) - window_count(walls_orig))),
        "glazing_ratio_diff": float(abs(glazing_ratio(walls_mod) - glazing_ratio(walls_orig))),
        "raster_l1": float(raster_l1(walls_orig, walls_mod, mask_a=m_orig, mask_b=m_mod)),
        "raster_iou_dist": float(raster_iou_dist(m_orig, m_mod)),
    }

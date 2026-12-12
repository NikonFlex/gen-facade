"""Метрика новизны и проверки на запоминание обучающей выборки (gf#571).

Сравнивает сгенерированные стены с обучающей выборкой (`train`) в стандартизованном по `train`
пространстве признаков `wall_features` (`[realism] features`):
- `mean_nn_dist`, `median_nn_dist`, `p05_nn_dist` — среднее, медиана и 5-й перцентиль L2-расстояния
  от каждой сгенерированной стены до ближайшей стены в `train`;
- `copy_rate` — доля сгенерированных стен, оказавшихся ближе порога `copy_threshold` к какой-либо
  стене `train` (почти точные копии);
- `ref_mean_nn_dist` и `nn_ratio = mean_nn_dist / ref_mean_nn_dist` — сопоставление с контрольной
  выборкой реальных стен `ref` (около 1,0 и выше — генерация не ближе к `train`, чем реальные дома).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy

from genfacade.config import Realism
from genfacade.metrics import realism
from genfacade.schema import FacadeSheet

DEFAULT_COPY_THRESHOLD = 0.15
QUERY_BLOCK = 64
TARGET_BLOCK = 1024


@dataclass(frozen=True)
class NoveltyReport:
    mean_nn_dist: float
    median_nn_dist: float
    p05_nn_dist: float
    copy_rate: float
    copy_threshold: float
    gen_size: int
    train_size: int
    ref_mean_nn_dist: float | None = None
    nn_ratio: float | None = None


def _train_stats(train: numpy.ndarray) -> tuple[numpy.ndarray, numpy.ndarray]:
    mean = train.mean(axis=0)
    scale = train.std(axis=0)
    scale[scale == 0] = 1.0
    return mean, scale


def _min_distances(query: numpy.ndarray, target: numpy.ndarray) -> numpy.ndarray:
    """L2-расстояние от каждой строки `query` до ближайшей строки `target` без раздувания RAM."""
    out = numpy.empty(len(query), dtype=numpy.float64)
    q64 = numpy.asarray(query, dtype=numpy.float64)
    t64 = numpy.asarray(target, dtype=numpy.float64)
    for qi in range(0, len(q64), QUERY_BLOCK):
        q_blk = q64[qi:qi + QUERY_BLOCK]
        best = numpy.full(len(q_blk), numpy.inf, dtype=numpy.float64)
        for ti in range(0, len(t64), TARGET_BLOCK):
            t_blk = t64[ti:ti + TARGET_BLOCK]
            diff = q_blk[:, None, :] - t_blk[None, :, :]
            blk_min = numpy.min(numpy.linalg.norm(diff, axis=2), axis=1)
            best = numpy.minimum(best, blk_min)
        out[qi:qi + QUERY_BLOCK] = best
    return out


def evaluate_matrix(
    gen: numpy.ndarray,
    train: numpy.ndarray,
    *,
    ref: numpy.ndarray | None = None,
    copy_threshold: float = DEFAULT_COPY_THRESHOLD,
) -> NoveltyReport | None:
    """Оценка новизны по готовым матрицам признаков стен (`N × D`)."""
    if not len(gen) or not len(train):
        return None
    mean, scale = _train_stats(train)
    train_s = (train - mean) / scale
    gen_s = (gen - mean) / scale

    dists = _min_distances(gen_s, train_s)
    mean_d = float(numpy.mean(dists))
    ref_mean: float | None = None
    nn_ratio: float | None = None
    if ref is not None and len(ref):
        ref_s = (ref - mean) / scale
        ref_mean = float(numpy.mean(_min_distances(ref_s, train_s)))
        nn_ratio = mean_d / ref_mean if ref_mean > 0 else None

    return NoveltyReport(
        mean_nn_dist=mean_d,
        median_nn_dist=float(numpy.median(dists)),
        p05_nn_dist=float(numpy.percentile(dists, 5)),
        copy_rate=float(numpy.mean(dists < copy_threshold)),
        copy_threshold=copy_threshold,
        gen_size=len(gen),
        train_size=len(train),
        ref_mean_nn_dist=ref_mean,
        nn_ratio=nn_ratio,
    )


def evaluate_sheets(
    gen_sheets: list[FacadeSheet],
    train_sheets: list[FacadeSheet],
    cfg: Realism,
    *,
    ref_sheets: list[FacadeSheet] | None = None,
    copy_threshold: float = DEFAULT_COPY_THRESHOLD,
) -> NoveltyReport | None:
    """Оценка новизны по спискам `FacadeSheet` через `realism.walls`."""
    gen_w = realism.walls(gen_sheets, cfg)
    train_w = realism.walls(train_sheets, cfg)
    ref_w = realism.walls(ref_sheets, cfg) if ref_sheets else None
    return evaluate_matrix(gen_w, train_w, ref=ref_w, copy_threshold=copy_threshold)


def _sheet_from_json(path: Path) -> FacadeSheet | None:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return None
    payload = raw.get("sheet") if "sheet" in raw and isinstance(raw["sheet"], dict) else raw
    if "facades" not in payload or "spec" not in payload:
        return None
    return FacadeSheet.model_validate(payload)


def load_sheets(folder: Path, limit: int | None = None) -> list[FacadeSheet]:
    """Читает `FacadeSheet` из папки прогонов (`*/sheet.json`) или сэмплов датасета (`*.json`)."""
    candidates: list[Path] = []
    for sub in sorted(folder.iterdir()):
        if sub.is_dir():
            for name in ("sheet.json", "06_sheet.json"):
                if (sub / name).is_file():
                    candidates.append(sub / name)
                    break
        elif sub.is_file() and sub.suffix == ".json" and not sub.name.startswith("_"):
            candidates.append(sub)
    if limit is not None and limit > 0:
        candidates = candidates[:limit]
    sheets: list[FacadeSheet] = []
    for path in candidates:
        sheet = _sheet_from_json(path)
        if sheet is not None:
            sheets.append(sheet)
    return sheets


def format_report(report: NoveltyReport) -> str:
    """Компактная таблица отчёта новизны для консоли."""
    lines = [
        f"walls: gen={report.gen_size}, train={report.train_size}",
        f"mean_nn_dist:   {report.mean_nn_dist:.4f}",
        f"median_nn_dist: {report.median_nn_dist:.4f}",
        f"p05_nn_dist:    {report.p05_nn_dist:.4f}",
        f"copy_rate (<{report.copy_threshold:.2f}): {report.copy_rate:.4f}",
    ]
    if report.ref_mean_nn_dist is not None:
        lines.append(f"ref_mean_nn_dist: {report.ref_mean_nn_dist:.4f}")
    if report.nn_ratio is not None:
        lines.append(f"nn_ratio (gen/ref): {report.nn_ratio:.4f}")
    return "\n".join(lines)

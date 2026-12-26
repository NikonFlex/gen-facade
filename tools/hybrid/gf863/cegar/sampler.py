"""Сэмплеры CEGAR (blind, logit_bias, trained_cegar, trained_zero_ablation) без поиска."""

from enum import StrEnum
from typing import Any

import torch

from tools.hybrid.gf862.core import drawing, net, predict

from .counterexample import (
    CH_AXIS_SIGNED,
    CH_CORNER_SIGNED,
    CH_DOOR_OVERLAP,
    CH_EDGE_WALL,
    CH_FLOOR_SIGNED,
    CH_GLAZING,
    CH_HEAD_SIGNED,
    CH_LIT_WALLS,
    CH_OVERLAP,
    CH_PIER,
    CH_ROOM_LIGHT,
    CH_SPAN_LEFT,
    CH_SPAN_RIGHT,
)

# Априорные коэффициенты смещения логитов (зафиксированы в протоколе до чтения ResPlan/val).
BIAS_LIGHT_ZERO_PENALTY = 2.2
BIAS_LIGHT_OPEN_BONUS = 1.6
BIAS_LIGHT_WIDTH_SLOPE = 0.12
BIAS_HEAD_SLOPE = 1.4
BIAS_CORNER_SLOPE = 1.8
BIAS_AXIS_SLOPE = 1.4
BIAS_COLLISION_WIDTH_SLOPE = 0.22
BIAS_COLLISION_TWIN_PENALTY = 1.4


class CegarArm(StrEnum):
    BLIND = "blind"
    LOGIT_BIAS = "logit_bias"
    TRAINED_CEGAR = "trained_cegar"
    TRAINED_ZERO = "trained_zero_ablation"


def _apply_header_bias(
    logits_row: torch.Tensor,
    cvec: torch.Tensor,
    limit_row: torch.Tensor,
) -> None:
    vocab = torch.arange(drawing.VOCAB, dtype=logits_row.dtype)
    corner = float(cvec[CH_CORNER_SIGNED].item())
    if abs(corner) > 1e-6:
        mid = float(limit_row[2].item()) / 2.0
        logits_row[2] += BIAS_CORNER_SLOPE * corner * (vocab - mid) / max(mid, 1.0)
    head = float(cvec[CH_HEAD_SIGNED].item())
    if abs(head) > 1e-6:
        mid_h = float(limit_row[0].item()) / 2.0
        tilt = BIAS_HEAD_SLOPE * head * (vocab - mid_h) / max(mid_h, 1.0)
        logits_row[0] += tilt
        logits_row[1] += tilt
    light = max(float(cvec[CH_LIT_WALLS].item()), float(cvec[CH_GLAZING].item()))
    if light > 1e-6:
        logits_row[0] += 0.4 * light * (vocab - 2.0)


def _apply_span_bias(
    logits_row: torch.Tensor,
    cvec: torch.Tensor,
    limit_row: torch.Tensor,
) -> None:
    vocab = torch.arange(drawing.VOCAB, dtype=logits_row.dtype)
    light = float(cvec[CH_ROOM_LIGHT].item())
    if light > 1e-6:
        logits_row[0, 0] -= BIAS_LIGHT_ZERO_PENALTY * light
        logits_row[0, 1:] += BIAS_LIGHT_OPEN_BONUS * light
        w_tilt = BIAS_LIGHT_WIDTH_SLOPE * light * vocab
        logits_row[4] += w_tilt
        logits_row[5] += w_tilt

    squeeze = max(
        float(cvec[CH_PIER].item()),
        float(cvec[CH_OVERLAP].item()),
        float(cvec[CH_DOOR_OVERLAP].item()),
        float(cvec[CH_EDGE_WALL].item()),
    )
    if squeeze > 1e-6:
        w_pen = BIAS_COLLISION_WIDTH_SLOPE * squeeze * vocab
        logits_row[4] -= w_pen
        logits_row[5] -= w_pen
        logits_row[0, 2] -= BIAS_COLLISION_TWIN_PENALTY * squeeze

    dx = (
        float(cvec[CH_AXIS_SIGNED].item())
        + float(cvec[CH_SPAN_LEFT].item())
        - float(cvec[CH_SPAN_RIGHT].item())
    )
    if abs(dx) > 1e-6:
        mid_x = float(limit_row[2].item()) / 2.0
        x_tilt = BIAS_AXIS_SLOPE * dx * (vocab - mid_x) / max(mid_x, 1.0)
        logits_row[2] += x_tilt
        logits_row[3] += x_tilt

    dy = float(cvec[CH_HEAD_SIGNED].item()) + float(cvec[CH_FLOOR_SIGNED].item())
    if abs(dy) > 1e-6:
        mid_y = float(limit_row[10].item()) / 2.0
        y_tilt = BIAS_HEAD_SLOPE * dy * (vocab - mid_y) / max(mid_y, 1.0)
        logits_row[10] += y_tilt
        logits_row[11] += y_tilt


def apply_counterexample_logit_bias(
    logits: torch.Tensor,
    batch: net.Batch,
    limits: torch.Tensor,
    cegar: torch.Tensor,
    active_masks: list[list[int]],
) -> torch.Tensor:
    """Модифицирует логиты ТОЛЬКО на строках из маски ремонта (без изменения остальных)."""
    out = logits.clone()
    for b_idx, rows in enumerate(active_masks):
        n_headers = int(batch.count[b_idx].item())
        for r in rows:
            if r >= out.size(1):
                continue
            if r < n_headers:
                _apply_header_bias(out[b_idx, r], cegar[b_idx, r], limits[b_idx, r])
            else:
                _apply_span_bias(out[b_idx, r], cegar[b_idx, r], limits[b_idx, r])
    return out


def _pack_cegar(batch: net.Batch, cegar_list: list[list[list[float]]]) -> torch.Tensor:
    bsz, n_rows = batch.wall.shape
    out = torch.zeros(bsz, n_rows, len(cegar_list[0][0]), dtype=torch.float32)
    for i, mat in enumerate(cegar_list):
        out[i, : len(mat)] = torch.tensor(mat, dtype=torch.float32)
    return out


@torch.inference_mode()
def draw_cegar(
    model: Any,
    jobs: list[tuple[dict[str, Any], int]],
    seed: int,
    parents: list[list[list[int]]],
    masks: list[list[int]],
    cegar_list: list[list[list[float]]] | None = None,
    use_logit_bias: bool = False,
) -> list[list[list[int]]]:
    """Один seeded-прогон MaskGIT с теми же uniform variates u и пороговым расписанием gf862."""
    rng = torch.Generator().manual_seed(seed)
    batch = net.pack(jobs)
    tokens = torch.full((*batch.wall.shape, 12), -2)
    for i, parent in enumerate(parents):
        tokens[i, : len(parent)] = torch.tensor(parent)
        tokens[i, masks[i]] = -2
    cegar_t = _pack_cegar(batch, cegar_list) if cegar_list is not None else None
    hd = batch.x[:, :, 0].bool().unsqueeze(-1)
    layout = ~hd & (torch.arange(12) < 2)
    limits = net.limits(batch, False)
    for k, threshold in enumerate((0.80, 0.0, 0.80, 0.0, 0.93, 0.84, 0.68, 0.0)):
        if cegar_t is not None and hasattr(model, "cegar_proj"):
            logits = model(batch, tokens, cegar_t)
        elif hasattr(model, "cegar_proj"):
            logits = model(batch, tokens, None)
        else:
            logits = model(batch, tokens)
        if use_logit_bias and cegar_t is not None:
            logits = apply_counterexample_logit_bias(logits, batch, limits, cegar_t, masks)
        guess, prob = predict.proposal(logits, limits, tokens, rng)
        stage = hd if k < 2 else layout if k < 4 else ~(hd | layout)
        take = stage & (tokens == -2) & (prob >= threshold)
        tokens = torch.where(take, guess, tokens)
        if k == 1:
            tokens = torch.where(hd & (torch.arange(12) >= 4), -1, tokens)
        if k == 3:
            tokens[:, :, 1].masked_fill_(~hd[:, :, 0] & (tokens[:, :, 0] != 2), -1)
    return predict.canonical(batch, tokens, False)

"""PSD RBF DPP kernel and autograd logit repulsion over early macro features."""

from dataclasses import dataclass

import torch
from torch.nn import functional

from tools.hybrid.gf862.core import drawing, net

from . import config

MASK_FILL = -1.0e6
EPS_NORM = 1.0e-6


@dataclass(frozen=True)
class StepContext:
    """Inputs required to compute one DPP logit-guidance step."""

    batch: net.Batch
    tokens: torch.Tensor
    raw_logits: torch.Tensor
    limits: torch.Tensor
    step: int
    temp: float
    cfg: config.DppConfig


@dataclass(frozen=True)
class StepTrace:
    """Diagnostic record for one MaskGIT step."""

    step: int
    lambda_k: float
    active_tokens: int
    logdet_before: float
    logdet_after: float
    grad_l2: float
    delta_max: float
    delta_l2: float


def token_mask(limits: torch.Tensor, tokens: torch.Tensor) -> torch.Tensor:
    """Boolean mask of disallowed token classes matching gf862 predict.py."""
    classes = torch.arange(drawing.VOCAB, device=limits.device)
    blocked = classes > limits.unsqueeze(-1)
    blocked[:, :, 8, 1] |= tokens[:, :, 0] == 3
    return blocked


def stage_mask(batch: net.Batch, step: int) -> torch.Tensor:
    """Return active (N, S, FIELDS) mask for MaskGIT stage at given step."""
    hd = batch.x[:, :, 0].bool().unsqueeze(-1)
    fields = torch.arange(drawing.FIELDS, device=batch.wall.device)
    layout = ~hd & (fields < 2)
    if step < 2:
        return hd.expand(-1, -1, drawing.FIELDS)
    if step < 4:
        return layout
    return ~(hd | layout)


def expected_probs(
    masked_logits: torch.Tensor,
    tokens: torch.Tensor,
    temp: float,
) -> torch.Tensor:
    """Combine soft masked distributions with fixed committed one-hot tokens."""
    soft = (masked_logits / temp).softmax(dim=-1)
    committed = functional.one_hot(tokens.clamp_min(0), num_classes=drawing.VOCAB).to(soft.dtype)
    active = (tokens >= 0).unsqueeze(-1)
    masked = (tokens == drawing.MASK).unsqueeze(-1)
    return torch.where(masked, soft, torch.where(active, committed, torch.zeros_like(soft)))


def _expected_scalar(probs: torch.Tensor, field: int, scale: float) -> torch.Tensor:
    vals = torch.arange(drawing.VOCAB, device=probs.device, dtype=probs.dtype)
    return (probs[:, :, field, :] * vals).sum(dim=-1) / scale


def _header_features(batch: net.Batch, probs: torch.Tensor) -> torch.Tensor:
    n_items = probs.shape[0]
    wall_count = int(batch.count[0].item())
    hd = probs[:, :wall_count]
    f0 = _expected_scalar(hd, 0, 5.0)
    f1 = _expected_scalar(hd, 1, 5.0) * (batch.x[:, :wall_count, 1] > 0).to(probs.dtype)
    belt = _expected_scalar(hd, 2, 8.0)
    pitch = _expected_scalar(hd, 3, 5.0)
    return torch.stack((f0, f1, belt, pitch), dim=-1).reshape(n_items, -1)


def _wall_weighted_pool(
    batch: net.Batch,
    span_feats: torch.Tensor,
) -> torch.Tensor:
    n_items, _, dim = span_feats.shape
    wall_count = int(batch.count[0].item())
    is_span = ~batch.x[:, :, 0].bool() & (batch.wall >= 0)
    weights = batch.length.clamp_min(0.0) * is_span.to(span_feats.dtype)
    out = span_feats.new_zeros((n_items, wall_count, dim))
    denom = span_feats.new_zeros((n_items, wall_count, 1))
    wall_idx = batch.wall.clamp_min(0).unsqueeze(-1).expand(-1, -1, dim)
    out.scatter_add_(1, wall_idx, span_feats * weights.unsqueeze(-1))
    denom.scatter_add_(1, batch.wall.clamp_min(0).unsqueeze(-1), weights.unsqueeze(-1))
    return (out / denom.clamp_min(EPS_NORM)).reshape(n_items, -1)


def _layout_features(batch: net.Batch, probs: torch.Tensor) -> torch.Tensor:
    count_probs = probs[:, :, 0, :4]
    mirror_prob = probs[:, :, 1, 1:2]
    return _wall_weighted_pool(batch, torch.cat((count_probs, mirror_prob), dim=-1))


def _geometry_features(batch: net.Batch, probs: torch.Tensor) -> torch.Tensor:
    parts = [
        _expected_scalar(probs, 2, 20.0).unsqueeze(-1),
        _expected_scalar(probs, 3, 20.0).unsqueeze(-1),
        _expected_scalar(probs, 4, 16.0).unsqueeze(-1),
        _expected_scalar(probs, 5, 16.0).unsqueeze(-1),
        _expected_scalar(probs, 6, 12.0).unsqueeze(-1),
        _expected_scalar(probs, 7, 12.0).unsqueeze(-1),
        probs[:, :, 8, :4],
        _expected_scalar(probs, 10, 4.0).unsqueeze(-1),
    ]
    return _wall_weighted_pool(batch, torch.cat(parts, dim=-1))


def stage_macro_features(
    batch: net.Batch,
    probs: torch.Tensor,
    step: int,
) -> torch.Tensor:
    """Extract active stage-aligned interpretable macro feature vector per member."""
    if step < 2:
        return _header_features(batch, probs)
    if step < 4:
        return _layout_features(batch, probs)
    return _geometry_features(batch, probs)


def psd_rbf_logdet(
    phi: torch.Tensor,
    sigma: float,
    jitter: float,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Compute strictly PSD RBF kernel L = K + jitter*I and exact log det(L)."""
    phi64 = phi.to(torch.float64)
    dim = max(1, phi64.shape[-1])
    diff = phi64.unsqueeze(1) - phi64.unsqueeze(0)
    dist_sq = (diff * diff).sum(dim=-1) / float(dim)
    kernel_mat = torch.exp(-dist_sq / (2.0 * sigma * sigma))
    eye = torch.eye(kernel_mat.shape[0], dtype=torch.float64, device=kernel_mat.device)
    mat = kernel_mat + jitter * eye
    chol = torch.linalg.cholesky(mat)
    logdet = 2.0 * chol.diagonal().log().sum()
    return mat, logdet


def zero_trace(step: int, lambda_k: float) -> StepTrace:
    """Return a zeroed diagnostic trace when DPP guidance is inactive."""
    return StepTrace(
        step=step,
        lambda_k=lambda_k,
        active_tokens=0,
        logdet_before=0.0,
        logdet_after=0.0,
        grad_l2=0.0,
        delta_max=0.0,
        delta_l2=0.0,
    )


def _clamp_direction(step: torch.Tensor, max_delta: float) -> torch.Tensor:
    peak = float(step.abs().max().item())
    if peak <= max_delta or peak == 0.0:
        return step
    return step * (max_delta / peak)


def dpp_logit_step(ctx: StepContext) -> tuple[torch.Tensor, StepTrace]:
    """Compute gradient-guided logit shift d(log det L)/d(logits) without net grads."""
    lambda_k = ctx.cfg.lambda_dpp * ctx.cfg.decay[ctx.step]
    zeros = torch.zeros_like(ctx.raw_logits)
    if lambda_k <= 0.0:
        return zeros, zero_trace(ctx.step, 0.0)
    blocked = token_mask(ctx.limits, ctx.tokens)
    masked_logits = ctx.raw_logits.masked_fill(blocked, MASK_FILL)
    logits_var = masked_logits.detach().requires_grad_(True)
    probs = expected_probs(logits_var, ctx.tokens, ctx.temp)
    phi = stage_macro_features(ctx.batch, probs, ctx.step)
    _, logdet_before = psd_rbf_logdet(phi, ctx.cfg.sigma, ctx.cfg.jitter)
    raw_grad = torch.autograd.grad(logdet_before, logits_var)[0]
    active_addr = stage_mask(ctx.batch, ctx.step) & (ctx.tokens == drawing.MASK)
    apply_mask = active_addr.unsqueeze(-1) & ~blocked
    active_count = int(active_addr.sum().item())
    if active_count == 0:
        return zeros, zero_trace(ctx.step, lambda_k)
    dim_scale = float(max(1, phi.shape[-1]))
    scaled = raw_grad * apply_mask.to(raw_grad.dtype) * (lambda_k * dim_scale)
    delta = _clamp_direction(scaled, ctx.cfg.max_delta).detach()
    with torch.no_grad():
        after_probs = expected_probs(masked_logits + delta, ctx.tokens, ctx.temp)
        after_phi = stage_macro_features(ctx.batch, after_probs, ctx.step)
        _, logdet_after = psd_rbf_logdet(after_phi, ctx.cfg.sigma, ctx.cfg.jitter)
    trace = StepTrace(
        step=ctx.step,
        lambda_k=float(lambda_k),
        active_tokens=active_count,
        logdet_before=float(logdet_before.item()),
        logdet_after=float(logdet_after.item()),
        grad_l2=float((raw_grad * apply_mask.to(raw_grad.dtype)).norm().item()),
        delta_max=float(delta.abs().max().item()),
        delta_l2=float(delta.norm().item()),
    )
    return delta, trace

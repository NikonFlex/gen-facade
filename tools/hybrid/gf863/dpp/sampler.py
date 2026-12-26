"""Synchronized MaskGIT sampler with CRN and optional DPP logit guidance."""

import time
from dataclasses import dataclass

import torch

from tools.hybrid.gf862.core import drawing, net, predict

from . import config, kernel


@dataclass(frozen=True)
class EnsembleOutput:
    """Outputs of one equal-budget generation run."""

    niches: list[int]
    tokens: list[list[list[int]]]
    traces: list[kernel.StepTrace]
    seconds: float


def sample_proposal(
    raw_logits: torch.Tensor,
    limits: torch.Tensor,
    tokens: torch.Tensor,
    u: torch.Tensor,
    temp: float,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Exact proposal matching gf862 predict.py with external CRN uniform u."""
    blocked = kernel.token_mask(limits, tokens)
    dist = (raw_logits.masked_fill(blocked, kernel.MASK_FILL) / temp).softmax(-1)
    draw = (dist.cumsum(-1) < u).sum(-1).minimum(limits)
    # Matches predict.py:19-23 so independent N=8 reproduces gf862/raw/before bitwise.
    conditional = (tokens[:, :, 0] == drawing.MASK) & (draw[:, :, 0] == 3)
    shape_logits = raw_logits[:, :, 8].masked_fill(
        torch.arange(drawing.VOCAB, device=raw_logits.device) == 1,
        kernel.MASK_FILL,
    )
    shape_cdf = (shape_logits / temp).softmax(-1).cumsum(-1)
    alt = (shape_cdf < u[:, :, 8]).sum(-1).clamp_max(3)
    draw[:, :, 8] = torch.where(conditional, alt, draw[:, :, 8])
    prob = dist.gather(-1, draw.unsqueeze(-1)).squeeze(-1)
    return draw, prob


def _commit_stage(
    tokens: torch.Tensor,
    guess: torch.Tensor,
    prob: torch.Tensor,
    batch: net.Batch,
    step: int,
    threshold: float,
    box: bool,
) -> torch.Tensor:
    hd = batch.x[:, :, 0].bool().unsqueeze(-1)
    active = kernel.stage_mask(batch, step)
    take = active & (tokens == drawing.MASK) & (prob >= threshold)
    updated = torch.where(take, guess, tokens)
    fields = torch.arange(drawing.FIELDS, device=tokens.device)
    if step == 1:
        updated = torch.where(hd & (fields >= 4), drawing.OFF, updated)
    if step == 3:
        updated[:, :, 1].masked_fill_(
            ~hd[:, :, 0] & ((updated[:, :, 0] != 2) | box),
            drawing.OFF,
        )
    return updated


def _run_step(
    model: net.Network,
    batch: net.Batch,
    tokens: torch.Tensor,
    limits: torch.Tensor,
    u: torch.Tensor,
    step: int,
    threshold: float,
    arm: config.SamplingArm,
    cfg: config.DppConfig,
) -> tuple[torch.Tensor, kernel.StepTrace]:
    temp = config.arm_temperature(arm)
    with torch.no_grad():
        raw_logits = model(batch, tokens)
    if arm is config.SamplingArm.DPP:
        delta, trace = kernel.dpp_logit_step(
            kernel.StepContext(
                batch=batch,
                tokens=tokens,
                raw_logits=raw_logits,
                limits=limits,
                step=step,
                temp=temp,
                cfg=cfg,
            )
        )
    else:
        delta = torch.zeros_like(raw_logits)
        trace = kernel.zero_trace(step, 0.0)
    guess, prob = sample_proposal(raw_logits + delta, limits, tokens, u, temp)
    updated = _commit_stage(
        tokens, guess, prob, batch, step, threshold, model.method == drawing.BOX
    )
    return updated, trace


def generate_ensemble(
    model: net.Network,
    plan: dict,
    budget: int,
    seed: int,
    arm: config.SamplingArm,
    cfg: config.DppConfig = config.DEFAULT_CONFIG,
) -> EnsembleOutput:
    """Generate exactly `budget` samples using the first `budget` niches and shared CRN."""
    if budget < 1 or budget > config.FULL_POOL_SIZE:
        raise ValueError(f"Budget out of range 1..{config.FULL_POOL_SIZE}: {budget}")
    niches = list(range(budget))
    jobs = [(plan, i) for i in niches]
    batch = net.pack(jobs)
    limits = net.limits(batch, model.method == drawing.BOX)
    tokens = torch.full((*batch.wall.shape, drawing.FIELDS), drawing.MASK)
    rng = torch.Generator().manual_seed(seed)
    traces: list[kernel.StepTrace] = []
    start = time.monotonic()
    for step, threshold in enumerate(config.MASKGIT_THRESHOLDS):
        u_full = torch.rand(
            (config.FULL_POOL_SIZE, tokens.shape[1], drawing.FIELDS, 1), generator=rng
        )
        tokens, trace = _run_step(
            model,
            batch,
            tokens,
            limits,
            u_full[:budget],
            step,
            threshold,
            arm,
            cfg,
        )
        traces.append(trace)
    elapsed = time.monotonic() - start
    canonical = predict.canonical(batch, tokens, model.method == drawing.BOX)
    return EnsembleOutput(niches=niches, tokens=canonical, traces=traces, seconds=elapsed)

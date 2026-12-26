"""Plan-level aggregation and paired bootstrap (seed 863, 10000 draws)."""

import math
from itertools import combinations

import numpy

from tools.hybrid.gf862.core import verifier

from . import config

METRIC_FIELDS: tuple[str, ...] = (
    "triple",
    "pair",
    "any",
    "types",
    "validTypes",
    "first",
    "firstValid",
    "valid",
    "geo",
    "structure",
    "brief",
    "full",
)


def diversity_size(samples: list[dict], field: str) -> int:
    """Maximum clique size of pairwise distinct samples passing `field`."""
    options = [s["walls"] for s in samples if s["metrics"][field]]
    if not options:
        return 0
    edges = {
        (i, j)
        for i, j in combinations(range(len(options)), 2)
        if verifier.different(options[i], options[j])
    }
    for size in range(len(options), 0, -1):
        for group in combinations(range(len(options)), size):
            if all(pair in edges for pair in combinations(group, 2)):
                return size
    return 0


def record_metrics(record: dict) -> dict[str, float]:
    """Compute per-house metrics for one (budget, arm) record."""
    samples = record["samples"]
    budget = len(samples)
    metrics = [s["metrics"] for s in samples]
    size_full = record["diversity_full"]
    size_valid = record["diversity_valid"]
    out = {
        "triple": float(size_full >= 3),
        "pair": float(size_full >= 2),
        "any": float(size_full >= 1),
        "types": float(size_full),
        "validTypes": float(size_valid),
        "first": float(metrics[0]["full"]),
        "firstValid": float(metrics[0]["valid"]),
        "valid": sum(float(m["valid"]) for m in metrics) / budget,
        "geo": sum(float(m["geo"]) for m in metrics) / budget,
        "structure": sum(float(m["structure"]) for m in metrics) / budget,
        "brief": sum(float(m["brief"]) for m in metrics) / budget,
        "full": sum(float(m["full"]) for m in metrics) / budget,
        "seconds": float(record["seconds"]),
        "changed_samples_vs_indep": float(record.get("changed_samples_vs_indep", 0)),
        "mean_logdet_delta": _mean_logdet_delta(record.get("dpp_trace", [])),
    }
    return out


def _mean_logdet_delta(traces: list[dict]) -> float:
    active = [t["logdet_after"] - t["logdet_before"] for t in traces if t["lambda_k"] > 0.0]
    if not active:
        return 0.0
    return float(sum(active) / len(active))


def _exact_sign_pvalue(wins: int, losses: int) -> float:
    total = wins + losses
    if total == 0:
        return 1.0
    tail = sum(math.comb(total, i) for i in range(min(wins, losses) + 1))
    return min(1.0, 2.0 * tail / (2**total))


def paired_bootstrap(
    values_a: list[float],
    values_b: list[float],
    seed: int = config.BOOTSTRAP_SEED,
    draws: int = config.BOOTSTRAP_DRAWS,
) -> dict[str, float | int]:
    """Paired bootstrap CI and two-sided exact sign test across houses."""
    diff = numpy.array(values_a, dtype=float) - numpy.array(values_b, dtype=float)
    rng = numpy.random.default_rng(seed)
    idx = rng.integers(0, len(diff), size=(draws, len(diff)))
    lo, hi = numpy.quantile(diff[idx].mean(axis=1), [0.025, 0.975])
    wins = int((diff > 0).sum())
    losses = int((diff < 0).sum())
    ties = int(len(diff) - wins - losses)
    return {
        "mean": float(diff.mean()),
        "lo": float(lo),
        "hi": float(hi),
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "p": _exact_sign_pvalue(wins, losses),
    }


def _arm_rows(records: list[dict], budget: int, arm: config.SamplingArm) -> list[dict]:
    chosen = [r for r in records if r["budget"] == budget and r["arm"] == arm.value]
    chosen.sort(key=lambda r: r["index"])
    return [record_metrics(r) for r in chosen]


def summarize_experiment(records: list[dict]) -> dict:
    """Build means and paired effects tables for all budgets and arms."""
    means: dict[str, dict[str, dict[str, float]]] = {}
    effects: dict[str, dict[str, dict[str, dict[str, float | int]]]] = {}
    comparisons = (
        (config.SamplingArm.DPP, config.SamplingArm.INDEPENDENT),
        (config.SamplingArm.DPP, config.SamplingArm.HIGH_TEMP),
        (config.SamplingArm.HIGH_TEMP, config.SamplingArm.INDEPENDENT),
    )
    for budget in config.BUDGETS:
        key_b = str(budget)
        by_arm = {arm: _arm_rows(records, budget, arm) for arm in config.ARM_ORDER}
        means[key_b] = {
            arm.value: {
                field: float(sum(row[field] for row in rows) / len(rows)) for field in rows[0]
            }
            for arm, rows in by_arm.items()
        }
        effects[key_b] = {}
        for arm_a, arm_b in comparisons:
            pair_key = f"{arm_a.value}-{arm_b.value}"
            effects[key_b][pair_key] = {
                field: paired_bootstrap(
                    [r[field] for r in by_arm[arm_a]],
                    [r[field] for r in by_arm[arm_b]],
                )
                for field in METRIC_FIELDS
            }
    return {
        "bootstrap_seed": config.BOOTSTRAP_SEED,
        "bootstrap_draws": config.BOOTSTRAP_DRAWS,
        "primary_metric": "triple",
        "means": means,
        "effects": effects,
    }

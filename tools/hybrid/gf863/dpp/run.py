"""Reproducible runner for gf#863 Block 3 DPP-Guided MaskGIT on 48 ResPlan/val."""

import json
from dataclasses import asdict
from pathlib import Path

import torch

from tools.hybrid.gf862.core import drawing, inputs, study, verifier

from . import config, sampler, stats

OUT = Path("outputs/gf863/dpp")
PROTOCOL_SHA_FILE = Path("outputs/gf863/protocol.sha256")
PROTOCOL_MD = Path("docs/hybrid/gf863/dpp.md")
CODE_DIR = Path("tools/hybrid/gf863/dpp")
RESVAL_PATH = inputs.FILES / "resval.json"
BEFORE_DIR = study.RAW / "before"
MULTI_PT = study.WEIGHTS / "multi.pt"
MULTI_JSON = study.WEIGHTS / "multi.json"


def _build_manifest() -> dict:
    code_hashes = {p.name: inputs.digest(p) for p in sorted(CODE_DIR.glob("*.py"))}
    before_hashes = {p.name: inputs.digest(p) for p in sorted(BEFORE_DIR.glob("*.json"))}
    return {
        "protocol_sha256_file": inputs.digest(PROTOCOL_SHA_FILE),
        "block_protocol_md": inputs.digest(PROTOCOL_MD),
        "code": code_hashes,
        "inputs": {
            "multi_pt": inputs.digest(MULTI_PT),
            "multi_json": inputs.digest(MULTI_JSON),
            "resval_json": inputs.digest(RESVAL_PATH),
            "before_count": len(before_hashes),
            "before": before_hashes,
        },
    }


def _count_changed_tokens(tokens_a: list, tokens_b: list) -> tuple[int, int]:
    changed_tokens = 0
    changed_samples = 0
    for sample_a, sample_b in zip(tokens_a, tokens_b, strict=True):
        diff = sum(
            val_a != val_b
            for row_a, row_b in zip(sample_a, sample_b, strict=True)
            for val_a, val_b in zip(row_a, row_b, strict=True)
        )
        changed_tokens += diff
        if diff > 0:
            changed_samples += 1
    return changed_tokens, changed_samples


def _evaluate_house(
    model,
    plan: dict,
    index: int,
    budget: int,
    arm: config.SamplingArm,
    indep_tokens: list | None,
) -> dict:
    seed = config.SEED_BASE + index
    out = sampler.generate_ensemble(model, plan, budget, seed, arm, config.DEFAULT_CONFIG)
    samples = []
    for niche, tok in zip(out.niches, out.tokens, strict=True):
        walls = drawing.decode(plan, tok, model.method)
        samples.append(
            {
                "niche": niche,
                "tokens": tok,
                "walls": walls,
                "metrics": verifier.verify(plan, walls),
            }
        )
    portfolio = verifier.portfolio(samples)
    div_full = stats.diversity_size(samples, "full")
    div_valid = stats.diversity_size(samples, "valid")
    if len(portfolio) != min(3, div_full):
        raise ValueError(f"Diversity mismatch on {plan['id']} N={budget} {arm.value}")
    if indep_tokens is None:
        changed_tokens, changed_samples = 0, 0
    else:
        changed_tokens, changed_samples = _count_changed_tokens(out.tokens, indep_tokens)
    return {
        "id": plan["id"],
        "index": index,
        "seed": seed,
        "budget": budget,
        "arm": arm.value,
        "temperature": config.arm_temperature(arm),
        "lambda_dpp": config.arm_lambda(arm, config.DEFAULT_CONFIG),
        "seconds": out.seconds,
        "samples": samples,
        "portfolio": portfolio,
        "diversity_full": div_full,
        "diversity_valid": div_valid,
        "dpp_trace": [asdict(t) for t in out.traces],
        "changed_tokens_vs_indep": changed_tokens,
        "changed_samples_vs_indep": changed_samples,
    }


def _check_before_parity(records: list[dict]) -> dict:
    indep8 = sorted(
        (
            r
            for r in records
            if r["budget"] == 8 and r["arm"] == config.SamplingArm.INDEPENDENT.value
        ),
        key=lambda r: r["index"],
    )
    mismatches = []
    exact_tokens = 0
    exact_walls = 0
    exact_metrics = 0
    exact_portfolio = 0
    for rec in indep8:
        ref = json.loads((BEFORE_DIR / f"{rec['index']:03}.json").read_text())
        ref_tokens = [s["tokens"] for s in ref["samples"]]
        got_tokens = [s["tokens"] for s in rec["samples"]]
        ref_walls = [s["walls"] for s in ref["samples"]]
        got_walls = [s["walls"] for s in rec["samples"]]
        ref_metrics = [s["metrics"] for s in ref["samples"]]
        got_metrics = [s["metrics"] for s in rec["samples"]]
        tok_ok = got_tokens == ref_tokens
        wall_ok = got_walls == ref_walls
        met_ok = got_metrics == ref_metrics
        port_ok = rec["portfolio"] == ref["portfolio"]
        exact_tokens += int(tok_ok)
        exact_walls += int(wall_ok)
        exact_metrics += int(met_ok)
        exact_portfolio += int(port_ok)
        if not (tok_ok and wall_ok and met_ok and port_ok):
            mismatches.append(rec["index"])
    return {
        "total": len(indep8),
        "exact_tokens": exact_tokens,
        "exact_walls": exact_walls,
        "exact_metrics": exact_metrics,
        "exact_portfolio": exact_portfolio,
        "mismatches": mismatches,
    }


def _check_lambda_zero(model, plan: dict) -> dict:
    zero_cfg = config.DppConfig(lambda_dpp=0.0)
    ok_by_budget = {}
    for budget in config.BUDGETS:
        indep = sampler.generate_ensemble(
            model, plan, budget, config.SEED_BASE, config.SamplingArm.INDEPENDENT, zero_cfg
        )
        dpp0 = sampler.generate_ensemble(
            model, plan, budget, config.SEED_BASE, config.SamplingArm.DPP, zero_cfg
        )
        ok_by_budget[str(budget)] = indep.tokens == dpp0.tokens
    return ok_by_budget


def run_all() -> dict:
    if not PROTOCOL_SHA_FILE.exists():
        raise FileNotFoundError(f"Missing frozen protocol hash: {PROTOCOL_SHA_FILE}")
    torch.set_num_threads(1)
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = _build_manifest()
    inputs.store(OUT / "manifest.json", manifest)

    model = study.load(study.MULTI)
    plans = json.loads(RESVAL_PATH.read_text())
    lambda_zero_ok = _check_lambda_zero(model, plans[0])
    if not all(lambda_zero_ok.values()):
        raise RuntimeError(f"lambda=0 parity failed: {lambda_zero_ok}")

    records = []
    for budget in config.BUDGETS:
        for index, plan in enumerate(plans):
            indep_rec = _evaluate_house(
                model, plan, index, budget, config.SamplingArm.INDEPENDENT, None
            )
            indep_tokens = [s["tokens"] for s in indep_rec["samples"]]
            records.append(indep_rec)
            for arm in (config.SamplingArm.HIGH_TEMP, config.SamplingArm.DPP):
                records.append(_evaluate_house(model, plan, index, budget, arm, indep_tokens))
        print(f"dpp N={budget} done ({len(plans)} houses)", flush=True)

    parity = _check_before_parity(records)
    summary = stats.summarize_experiment(records)
    summary["parity_before_n8"] = parity
    summary["lambda_zero_parity"] = lambda_zero_ok
    summary["manifest_sha256"] = inputs.digest(OUT / "manifest.json")

    raw_payload = {
        "manifest": manifest,
        "config": {
            "budgets": list(config.BUDGETS),
            "arms": [a.value for a in config.ARM_ORDER],
            "temperatures": {a.value: config.arm_temperature(a) for a in config.ARM_ORDER},
            "lambda_dpp": config.DEFAULT_CONFIG.lambda_dpp,
            "decay": list(config.DEFAULT_CONFIG.decay),
            "sigma": config.DEFAULT_CONFIG.sigma,
            "jitter": config.DEFAULT_CONFIG.jitter,
            "max_delta": config.DEFAULT_CONFIG.max_delta,
            "seed_base": config.SEED_BASE,
            "bootstrap_seed": config.BOOTSTRAP_SEED,
            "bootstrap_draws": config.BOOTSTRAP_DRAWS,
        },
        "parity_before_n8": parity,
        "lambda_zero_parity": lambda_zero_ok,
        "records": records,
    }
    inputs.store(OUT / "raw.json", raw_payload)
    inputs.store(OUT / "summary.json", summary)
    return summary


if __name__ == "__main__":
    result = run_all()
    print("PARITY:", json.dumps(result["parity_before_n8"]), flush=True)
    print("LAMBDA0:", json.dumps(result["lambda_zero_parity"]), flush=True)
    for b, arms in result["means"].items():
        for a, m in arms.items():
            print(
                f"N={b} {a:11s} triple={m['triple']:.4f} pair={m['pair']:.4f} "
                f"types={m['types']:.3f} full={m['full']:.4f} valid={m['valid']:.4f} "
                f"chg={m['changed_samples_vs_indep']:.2f} dld={m['mean_logdet_delta']:.4f} "
                f"s={m['seconds']:.3f}",
                flush=True,
            )

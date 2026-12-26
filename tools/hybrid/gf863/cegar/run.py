"""Честное сравнение 4 ветвей CEGAR на 219 естественных отказах 48 ResPlan/val (gf#863 Блок 4)."""

import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy
import torch

from tools.hybrid.gf862.core import drawing, inputs, repair, study, verifier

from .counterexample import CEGAR_DIM, build_counterexample
from .model import CegarNetwork
from .sampler import CegarArm, draw_cegar

PROTOCOL_SHA = Path("outputs/gf863/protocol.sha256")
GF862_ROOT = Path("outputs/gf862")
OUT_DIR = Path("outputs/gf863/cegar")
BOOT_SEED = 863
BOOT_SAMPLES = 10000
ARMS = (
    CegarArm.BLIND,
    CegarArm.LOGIT_BIAS,
    CegarArm.TRAINED_CEGAR,
    CegarArm.TRAINED_ZERO,
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paired_diff_bootstrap(a: list[float], b: list[float], seed: int = BOOT_SEED) -> dict[str, Any]:
    arr_a = numpy.array(a, dtype=float)
    arr_b = numpy.array(b, dtype=float)
    diff = arr_a - arr_b
    boot = numpy.random.default_rng(seed).integers(0, len(a), size=(BOOT_SAMPLES, len(a)))
    lo, hi = numpy.quantile(diff[boot].mean(1), [0.025, 0.975])
    wins = int((diff > 0).sum())
    losses = int((diff < 0).sum())
    n_nz = wins + losses
    p = min(1.0, 2 * sum(math.comb(n_nz, k) for k in range(min(wins, losses) + 1)) / (2**n_nz))
    return {
        "mean": float(diff.mean()),
        "lo": float(lo),
        "hi": float(hi),
        "wins": wins,
        "losses": losses,
        "ties": len(a) - n_nz,
        "p": float(p),
    }


def repair_rate_ratio_bootstrap(
    num: list[int],
    den: list[int],
    seed: int = BOOT_SEED,
) -> dict[str, Any]:
    """Bootstrap-отношение сумм sum(num_boot) / sum(den_boot) по всем 48 домам."""
    a = numpy.array(num, dtype=float)
    b = numpy.array(den, dtype=float)
    sum_a = float(a.sum())
    sum_b = float(b.sum())
    point = (sum_a / sum_b) if sum_b > 0.0 else None
    boot = numpy.random.default_rng(seed).integers(0, len(a), size=(BOOT_SAMPLES, len(a)))
    num_s = a[boot].sum(1)
    den_s = b[boot].sum(1)
    valid = den_s > 0.0
    ratios = num_s[valid] / den_s[valid]
    if len(ratios) == 0:
        return {
            "ratio": point,
            "lo": None,
            "hi": None,
            "valid_boot": 0,
            "sum_num": sum_a,
            "sum_den": sum_b,
        }
    lo, hi = numpy.quantile(ratios, [0.025, 0.975])
    return {
        "ratio": point,
        "lo": float(lo),
        "hi": float(hi),
        "valid_boot": int(valid.sum()),
        "sum_num": sum_a,
        "sum_den": sum_b,
    }


def _run_arm_on_house(
    plan: dict[str, Any],
    nat: dict[str, Any],
    owners: list[int],
    arm: CegarArm,
    models: dict[str, Any],
) -> dict[str, Any]:
    items = nat["parents"]
    ids = nat["ids"]
    seed = int(nat["seed"])
    causes_list = nat["causes"]
    masked = [causes_list[i] for i in ids]
    parents = [items[i]["tokens"] for i in ids]
    cegar_list = [
        build_counterexample(plan, items[i]["walls"], items[i]["metrics"], causes_list[i])
        for i in ids
    ]
    zero_list = [[[0.0] * CEGAR_DIM for _ in mat] for mat in cegar_list]

    started = time.perf_counter()
    if ids:
        jobs = [(plan, i) for i in ids]
        if arm is CegarArm.BLIND:
            tokens = draw_cegar(models["multi"], jobs, seed, parents, masked, None, False)
        elif arm is CegarArm.LOGIT_BIAS:
            tokens = draw_cegar(models["multi"], jobs, seed, parents, masked, cegar_list, True)
        elif arm is CegarArm.TRAINED_CEGAR:
            tokens = draw_cegar(models["cegar"], jobs, seed, parents, masked, cegar_list, False)
        else:
            tokens = draw_cegar(models["cegar"], jobs, seed, parents, masked, zero_list, False)
    else:
        tokens = []
    seconds = time.perf_counter() - started

    final = list(items)
    accepted = [s for s in items if s["metrics"]["full"]]
    edits: list[dict[str, Any]] = []
    for i, tok, mask, cvec in zip(ids, tokens, masked, cegar_list, strict=True):
        child = study.sample(plan, tok, study.MULTI)
        off = [j for j, v in enumerate(tok) if j not in mask and v != items[i]["tokens"][j]]
        full = bool(child["metrics"]["full"])
        duplicate = full and any(
            not verifier.different(child["walls"], a["walls"]) for a in accepted
        )
        if full and not duplicate:
            accepted.append(child)
            final[i] = child
        loc = repair.locality(owners, mask, items[i], child)
        edits.append(
            {
                "index": i,
                "mask": mask,
                "counterexample": cvec,
                "child": child,
                "duplicate": duplicate,
                "unmaskedEdits": len(off),
                **loc,
            }
        )
    return {
        "seconds": seconds,
        "edits": edits,
        "portfolio": verifier.portfolio(final),
        "full": len(accepted),
        "frozenChanges": 0,
    }


def _arm_rows(houses: list[dict[str, Any]], arm: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for h in houses:
        data = h["arms"][arm]
        edits = data["edits"]
        n_parent = sum(int(s["metrics"]["full"]) for s in h["parents"])
        ids = data["portfolio"]
        rows.append(
            {
                "id": h["id"],
                "attempts": len(h["ids"]),
                "raw_repaired": sum(int(e["child"]["metrics"]["full"]) for e in edits),
                "accepted_recovered": int(data["full"]) - n_parent,
                "duplicates": sum(int(e["duplicate"]) for e in edits),
                "full_frac": float(data["full"]) / 8.0,
                "pair_rate": float(len(ids) >= 2),
                "triple_rate": float(len(ids) == 3),
                "budget": sum(len(e["mask"]) for e in edits),
                "unmaskedEdits": sum(int(e["unmaskedEdits"]) for e in edits),
                "changedWalls": sum(int(e["changedWalls"]) for e in edits),
                "otherWalls": sum(int(e["otherWalls"]) for e in edits),
                "changedAxes": sum(int(e["changedAxes"]) for e in edits),
                "otherAxes": sum(int(e["otherAxes"]) for e in edits),
                "frozenChanges": int(data["frozenChanges"]),
                "seconds": float(data["seconds"]),
            }
        )
    return rows


def _summarize_arm(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {k: sum(r[k] for r in rows) for k in rows[0] if k != "id"}
    means = {k: float(counts[k]) / len(rows) for k in counts}
    attempts = max(counts["attempts"], 1)
    means["raw_repair_rate"] = float(counts["raw_repaired"]) / attempts
    return {"counts": counts, "means": means, "rows": rows}


def run_eval(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    if not PROTOCOL_SHA.exists():
        raise FileNotFoundError(f"Refusing to run before {PROTOCOL_SHA} exists")
    ckpt_path = out_dir / "cegar_model.pt"
    manifest_path = out_dir / "train_manifest.json"
    if not ckpt_path.exists() or not manifest_path.exists():
        raise FileNotFoundError("Train cegar_model.pt and train_manifest.json first")

    torch.set_num_threads(1)
    multi = study.load(study.MULTI)
    cegar_model = CegarNetwork(CEGAR_DIM)
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    cegar_model.load_state_dict(ckpt["state_dict"])
    cegar_model.eval()
    models = {"multi": multi, "cegar": cegar_model}

    plans = json.loads((GF862_ROOT / "data" / "resval.json").read_text(encoding="utf-8"))
    houses: list[dict[str, Any]] = []
    blind_mismatches = 0
    per_arm_sec = {arm.value: 0.0 for arm in ARMS}
    eval_start = time.perf_counter()

    for idx, plan in enumerate(plans):
        nat = json.loads((GF862_ROOT / "extra" / "natural" / f"{idx:03}.json").read_text())
        owners = [w for w, _, _ in drawing.rows(plan)]
        arms_out: dict[str, Any] = {}
        for arm in ARMS:
            res = _run_arm_on_house(plan, nat, owners, arm, models)
            arms_out[arm.value] = res
            per_arm_sec[arm.value] += float(res["seconds"])
        # Hard identity check of blind vs gf862 natural/cause.
        gf_edits = nat["arms"][repair.CAUSE]["edits"]
        bl_edits = arms_out[CegarArm.BLIND.value]["edits"]
        for ge, be in zip(gf_edits, bl_edits, strict=True):
            if ge["child"]["tokens"] != be["child"]["tokens"] or ge["duplicate"] != be["duplicate"]:
                blind_mismatches += 1
        houses.append(
            {
                "index": idx,
                "id": plan["id"],
                "seed": int(nat["seed"]),
                "ids": nat["ids"],
                "causes": nat["causes"],
                "parents": nat["parents"],
                "portfolio": nat["portfolio"],
                "arms": arms_out,
            }
        )
    eval_total = time.perf_counter() - eval_start

    arm_summaries = {arm.value: _summarize_arm(_arm_rows(houses, arm.value)) for arm in ARMS}
    blind_rows = arm_summaries[CegarArm.BLIND.value]["rows"]
    identity = {
        "houses_checked": len(houses),
        "attempts": arm_summaries[CegarArm.BLIND.value]["counts"]["attempts"],
        "blind_raw_full": arm_summaries[CegarArm.BLIND.value]["counts"]["raw_repaired"],
        "mismatches": blind_mismatches,
        "exact_match": blind_mismatches == 0,
    }

    pairs_to_compare = (
        (CegarArm.LOGIT_BIAS.value, CegarArm.BLIND.value),
        (CegarArm.TRAINED_CEGAR.value, CegarArm.BLIND.value),
        (CegarArm.TRAINED_CEGAR.value, CegarArm.TRAINED_ZERO.value),
        (CegarArm.TRAINED_CEGAR.value, CegarArm.LOGIT_BIAS.value),
    )
    comparisons: dict[str, Any] = {}
    for a_name, b_name in pairs_to_compare:
        ra = arm_summaries[a_name]["rows"]
        rb = arm_summaries[b_name]["rows"]
        comparisons[f"{a_name}-{b_name}"] = {
            "accepted_repair_rate_ratio": repair_rate_ratio_bootstrap(
                [r["accepted_recovered"] for r in ra],
                [r["accepted_recovered"] for r in rb],
            ),
            "repair_rate_ratio": repair_rate_ratio_bootstrap(
                [r["raw_repaired"] for r in ra],
                [r["raw_repaired"] for r in rb],
            ),
            "raw_repaired_per_house": paired_diff_bootstrap(
                [float(r["raw_repaired"]) for r in ra],
                [float(r["raw_repaired"]) for r in rb],
            ),
            "accepted_recovered_per_house": paired_diff_bootstrap(
                [float(r["accepted_recovered"]) for r in ra],
                [float(r["accepted_recovered"]) for r in rb],
            ),
            "full_frac": paired_diff_bootstrap(
                [r["full_frac"] for r in ra],
                [r["full_frac"] for r in rb],
            ),
            "pair_rate": paired_diff_bootstrap(
                [r["pair_rate"] for r in ra],
                [r["pair_rate"] for r in rb],
            ),
            "triple_rate": paired_diff_bootstrap(
                [r["triple_rate"] for r in ra],
                [r["triple_rate"] for r in rb],
            ),
        }

    if len(blind_rows) != 48:
        raise ValueError(f"Expected 48 eval houses, got {len(blind_rows)}")

    raw_payload = {
        "schema": "gf863-cegar-raw-v1",
        "protocol_sha256": _sha256_file(PROTOCOL_SHA),
        "train_manifest_sha256": _sha256_file(manifest_path),
        "model_sha256": _sha256_file(ckpt_path),
        "blind_identity_vs_gf862": identity,
        "timing_seconds": {
            "train": float(ckpt.get("train_seconds", 0.0)),
            "eval_total": eval_total,
            "per_arm": per_arm_sec,
        },
        "houses": houses,
    }
    inputs.store(out_dir / "raw.json", raw_payload)
    summary = {
        "schema": "gf863-cegar-summary-v1",
        "protocol_sha256": raw_payload["protocol_sha256"],
        "train_manifest_sha256": raw_payload["train_manifest_sha256"],
        "model_sha256": raw_payload["model_sha256"],
        "blind_identity_vs_gf862": identity,
        "bootstrap_seed": BOOT_SEED,
        "bootstrap_samples": BOOT_SAMPLES,
        "timing_seconds": raw_payload["timing_seconds"],
        "arms": arm_summaries,
        "comparisons": comparisons,
    }
    inputs.store(out_dir / "summary.json", summary)
    return summary


if __name__ == "__main__":
    out = run_eval()
    print(
        json.dumps(
            {
                "identity": out["blind_identity_vs_gf862"],
                "counts": {k: v["counts"] for k, v in out["arms"].items()},
                "comparisons": out["comparisons"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )

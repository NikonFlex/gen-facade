"""Разведочная абляция pure_zero (cvec=0 на всём обучении и выдаче) поверх cegar/* (gf#863)."""

import hashlib
import json
import math
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy
import torch

from tools.hybrid.gf862.core import drawing, inputs
from tools.hybrid.gf863.cegar import model, run, train
from tools.hybrid.gf863.cegar.counterexample import CEGAR_DIM
from tools.hybrid.gf863.cegar.sampler import CegarArm

CEGAR_DIR = Path("outputs/gf863/cegar")
OUT_DIR = Path("outputs/gf863/zero")
GF862_ROOT = Path("outputs/gf862")
BOOT_SEED = 863
BOOT_SAMPLES = 10000


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_zero_forward(
    orig_forward: Callable[..., torch.Tensor],
) -> Callable[..., torch.Tensor]:
    """Оборачивает CegarNetwork.forward, принудительно обнуляя вход контрпримера."""

    def zero_forward(
        self: model.CegarNetwork,
        batch: Any,
        tokens: torch.Tensor,
        cegar: torch.Tensor | None = None,
    ) -> torch.Tensor:
        zero_c = None if cegar is None else torch.zeros_like(cegar)
        return orig_forward(self, batch, tokens, zero_c)

    return zero_forward


def pooled_rate_diff_bootstrap(
    acc_a: list[int],
    acc_b: list[int],
    attempts: list[int],
    seed: int = BOOT_SEED,
) -> dict[str, Any]:
    """Bootstrap-разность долей (sum(a)/sum(att) - sum(b)/sum(att)) по домам."""
    a = numpy.array(acc_a, dtype=float)
    b = numpy.array(acc_b, dtype=float)
    att = numpy.array(attempts, dtype=float)
    tot_att = float(att.sum())
    point = ((float(a.sum()) - float(b.sum())) / tot_att) if tot_att > 0.0 else None
    boot = numpy.random.default_rng(seed).integers(0, len(a), size=(BOOT_SAMPLES, len(a)))
    att_s = att[boot].sum(1)
    valid = att_s > 0.0
    diffs = (a[boot].sum(1)[valid] - b[boot].sum(1)[valid]) / att_s[valid]
    if len(diffs) == 0:
        return {
            "rate_a": None,
            "rate_b": None,
            "diff": point,
            "lo": None,
            "hi": None,
            "valid_boot": 0,
        }
    lo, hi = numpy.quantile(diffs, [0.025, 0.975])
    house_d = a - b
    wins = int((house_d > 0).sum())
    losses = int((house_d < 0).sum())
    n_nz = wins + losses
    p = min(1.0, 2 * sum(math.comb(n_nz, k) for k in range(min(wins, losses) + 1)) / (2**n_nz))
    return {
        "rate_a": float(a.sum() / tot_att),
        "rate_b": float(b.sum() / tot_att),
        "diff": point,
        "lo": float(lo),
        "hi": float(hi),
        "valid_boot": int(valid.sum()),
        "wins": wins,
        "losses": losses,
        "ties": len(a) - n_nz,
        "p": float(p),
    }


def _eval_zero_on_resval(
    ckpt_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any], float]:
    net_model = model.CegarNetwork(CEGAR_DIM)
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    net_model.load_state_dict(ckpt["state_dict"])
    net_model.eval()
    nz = int(torch.count_nonzero(net_model.cegar_proj.weight).item())
    if nz != 0:
        raise ValueError(f"Expected zero cegar_proj.weight, got {nz} non-zero entries")
    models = {"multi": None, "cegar": net_model}
    plans = json.loads((GF862_ROOT / "data" / "resval.json").read_text(encoding="utf-8"))
    houses: list[dict[str, Any]] = []
    started = time.perf_counter()
    for idx, plan in enumerate(plans):
        nat = json.loads((GF862_ROOT / "extra" / "natural" / f"{idx:03}.json").read_text())
        owners = [w for w, _, _ in drawing.rows(plan)]
        res = run._run_arm_on_house(plan, nat, owners, CegarArm.TRAINED_ZERO, models)
        houses.append(
            {
                "index": idx,
                "id": plan["id"],
                "seed": int(nat["seed"]),
                "ids": nat["ids"],
                "causes": nat["causes"],
                "parents": nat["parents"],
                "portfolio": nat["portfolio"],
                "arms": {"pure_zero": res},
            }
        )
    elapsed = time.perf_counter() - started
    arm_sum = run._summarize_arm(run._arm_rows(houses, "pure_zero"))
    return houses, arm_sum, elapsed


def _write_artifacts_sha(out_dir: Path) -> Path:
    entries = [
        f"{_sha256_file(p)}  {p.name}"
        for p in sorted(out_dir.iterdir())
        if p.is_file() and p.name != "artifacts.sha256"
    ]
    sha_path = out_dir / "artifacts.sha256"
    sha_path.write_text("\n".join(entries) + "\n", encoding="utf-8")
    return sha_path


def run_zero_ablation(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    """Обучает и оценивает чистую абляцию pure_zero (cvec=0 везде) без изменения старых файлов."""
    if not run.PROTOCOL_SHA.exists():
        raise FileNotFoundError(f"Missing {run.PROTOCOL_SHA}")
    torch.set_num_threads(1)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Monkey-patch forward ONLY in this isolated process so cegar/train & run stay untouched.
    orig_forward = model.CegarNetwork.forward
    model.CegarNetwork.forward = make_zero_forward(orig_forward)  # type: ignore[method-assign]
    try:
        train_info = train.train_cegar(out_dir=out_dir, epochs=train.EPOCHS)
        ref_manifest_sha = _sha256_file(CEGAR_DIR / "train_manifest.json")
        zero_manifest_sha = _sha256_file(out_dir / "train_manifest.json")
        if zero_manifest_sha != ref_manifest_sha:
            raise ValueError(f"Train manifest mismatch: {zero_manifest_sha} != {ref_manifest_sha}")
        houses, arm_sum, eval_sec = _eval_zero_on_resval(out_dir / "cegar_model.pt")
    finally:
        model.CegarNetwork.forward = orig_forward  # type: ignore[method-assign]

    cegar_sum = json.loads((CEGAR_DIR / "summary.json").read_text(encoding="utf-8"))
    zero_rows = arm_sum["rows"]
    attempts = [r["attempts"] for r in zero_rows]
    comparisons: dict[str, Any] = {}
    for ref_arm in (
        CegarArm.TRAINED_CEGAR.value,
        CegarArm.TRAINED_ZERO.value,
        CegarArm.BLIND.value,
    ):
        ref_rows = cegar_sum["arms"][ref_arm]["rows"]
        comparisons[f"pure_zero-{ref_arm}"] = {
            "pooled_accepted_rate_diff": pooled_rate_diff_bootstrap(
                [r["accepted_recovered"] for r in zero_rows],
                [r["accepted_recovered"] for r in ref_rows],
                attempts,
            ),
            "accepted_repair_rate_ratio": run.repair_rate_ratio_bootstrap(
                [r["accepted_recovered"] for r in zero_rows],
                [r["accepted_recovered"] for r in ref_rows],
            ),
            "full_frac": run.paired_diff_bootstrap(
                [r["full_frac"] for r in zero_rows],
                [r["full_frac"] for r in ref_rows],
            ),
            "triple_rate": run.paired_diff_bootstrap(
                [r["triple_rate"] for r in zero_rows],
                [r["triple_rate"] for r in ref_rows],
            ),
        }

    raw_payload = {
        "schema": "gf863-zero-ablation-raw-v1",
        "exploratory": True,
        "protocol_sha256": _sha256_file(run.PROTOCOL_SHA),
        "train_manifest_identical": True,
        "train_manifest_sha256": zero_manifest_sha,
        "model_sha256": train_info["model_sha256"],
        "timing_seconds": {"train": train_info["train_seconds"], "eval": eval_sec},
        "houses": houses,
    }
    inputs.store(out_dir / "raw.json", raw_payload)
    summary = {
        "schema": "gf863-zero-ablation-summary-v1",
        "exploratory": True,
        "protocol_sha256": raw_payload["protocol_sha256"],
        "train_manifest_identical": True,
        "train_manifest_sha256": zero_manifest_sha,
        "model_sha256": train_info["model_sha256"],
        "cegar_proj_nonzero": 0,
        "bootstrap_seed": BOOT_SEED,
        "bootstrap_samples": BOOT_SAMPLES,
        "timing_seconds": raw_payload["timing_seconds"],
        "pure_zero": arm_sum,
        "reference_counts": {
            arm: cegar_sum["arms"][arm]["counts"]
            for arm in (
                CegarArm.BLIND.value,
                CegarArm.TRAINED_CEGAR.value,
                CegarArm.TRAINED_ZERO.value,
            )
        },
        "comparisons": comparisons,
    }
    inputs.store(out_dir / "summary.json", summary)
    _write_artifacts_sha(out_dir)
    return summary


if __name__ == "__main__":
    out = run_zero_ablation()
    print(
        json.dumps(
            {
                "train_manifest_identical": out["train_manifest_identical"],
                "cegar_proj_nonzero": out["cegar_proj_nonzero"],
                "counts": out["pure_zero"]["counts"],
                "comparisons": out["comparisons"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )

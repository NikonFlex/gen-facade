"""Экспорт strict_fixed.json и pairs_full.json (gf#862 Блок 5, без переобучения)."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import torch

from .data import HELDOUT_FAMILY, TRAIN_FAMILIES, FacadeGeom, load_train_sample
from .eval import POOL_SEED, _build_pairs, _roc_auc
from .hacking import DEFAULT_LAMBDA_TR, DEFAULT_TRUST_TAU, build_candidate_pool
from .model import NeuralHarmonyCritic, score_facade, set_single_thread
from .strict import _aggregate_selector, select_strict


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _export_pairs_full(
    critic: NeuralHarmonyCritic,
    eval_houses: list[FacadeGeom],
    out_dir: Path,
) -> dict[str, Any]:
    families = (*TRAIN_FAMILIES, HELDOUT_FAMILY)
    rows: list[dict[str, Any]] = []
    stats: dict[str, dict[str, float]] = {}
    for fam in families:
        pairs = _build_pairs(eval_houses, (fam,), per_family=2, seed_offset=500)
        hits = 0.0
        margins: list[float] = []
        clean_scores: list[float] = []
        bad_scores: list[float] = []
        for clean, bad, _ in pairs:
            sc = score_facade(critic, clean)
            sb = score_facade(critic, bad)
            margin = sc - sb
            hits += 1.0 if margin > 0.0 else (0.5 if margin == 0.0 else 0.0)
            margins.append(margin)
            clean_scores.append(sc)
            bad_scores.append(sb)
            rows.append(
                {
                    "house_id": clean.house_id,
                    "family": fam.value,
                    "heldout": fam is HELDOUT_FAMILY,
                    "score_clean": sc,
                    "score_bad": sb,
                    "margin": margin,
                    "ok": margin > 0.0,
                }
            )
        stats[fam.value] = {
            "heldout": float(fam is HELDOUT_FAMILY),
            "n": len(pairs),
            "pair_acc": round(hits / max(len(pairs), 1), 4),
            "auc": _roc_auc(clean_scores, bad_scores),
            "mean_margin": round(sum(margins) / max(len(margins), 1), 4),
        }
    manifest_path = out_dir / "split_manifest.json"
    ckpt_path = out_dir / "critic.pt"
    payload = {
        "schema": "gf862-critic-pairs-full-v1",
        "manifest_sha256": _sha256(manifest_path),
        "critic_sha256": _sha256(ckpt_path),
        "precision": "full_float64_unrounded",
        "pair_count": len(rows),
        "family_eval_recomputed": stats,
        "pairs": rows,
    }
    (out_dir / "pairs_full.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return payload


def run_fixed_export(manual_dir: Path, out_dir: Path) -> dict[str, Any]:
    """Считает strict_fixed.json и pairs_full.json на замороженных весах critic.pt."""
    set_single_thread()
    manifest_path = out_dir / "split_manifest.json"
    ckpt_path = out_dir / "critic.pt"
    pre_sha_path = out_dir / "pre_trust_fix" / "pre_trust_fix.sha256"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    eval_houses = [load_train_sample(manual_dir / name) for name in manifest["eval_files"]]

    critic = NeuralHarmonyCritic()
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    critic.load_state_dict(ckpt["state_dict"])
    critic.eval()

    records: list[dict[str, Any]] = []
    for h in eval_houses:
        pool = build_candidate_pool(h, POOL_SEED)
        records.append(select_strict(h, pool, lambda g: score_facade(critic, g)))

    summary = {
        mode: _aggregate_selector(records, mode)
        for mode in ("unprotected", "physics_only", "protected")
    }
    strict_payload = {
        "schema": "gf862-critic-strict-fixed-v1",
        "trust_distance_key": "(wall.index, opening_id)",
        "manifest_sha256": _sha256(manifest_path),
        "critic_sha256": _sha256(ckpt_path),
        "pre_trust_fix_archive_sha256": (_sha256(pre_sha_path) if pre_sha_path.exists() else None),
        "pool_seed": POOL_SEED,
        "trust_tau": DEFAULT_TRUST_TAU,
        "lambda_tr": DEFAULT_LAMBDA_TR,
        "eval_houses": len(records),
        "total_candidates": sum(r["pool_size"] for r in records),
        "summary": summary,
        "houses": records,
    }
    (out_dir / "strict_fixed.json").write_text(
        json.dumps(strict_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    pairs_payload = _export_pairs_full(critic, eval_houses, out_dir)
    return {"strict_fixed": summary, "pairs_count": pairs_payload["pair_count"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run_fixed_export(args.data, args.out), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

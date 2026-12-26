"""Запуск обучения/оценки Блока 5 (gf#862): критик, HEAD_DRIFT и Reward Hacking."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import torch

from .data import (
    HELDOUT_FAMILY,
    TRAIN_FAMILIES,
    DistortionFamily,
    FacadeGeom,
    apply_distortion,
    list_manual_train_split,
    load_train_sample,
    write_split_manifest,
)
from .hacking import build_candidate_pool, compare_selectors
from .model import (
    CRITIC_TRAIN_SEED,
    count_parameters,
    score_facade,
    set_single_thread,
    train_critic,
)
from .render import render_comparison_svg

POOL_SEED = 862511
PAIRS_PER_FAMILY = 4


def _build_pairs(
    houses: list[FacadeGeom],
    families: tuple[DistortionFamily, ...],
    per_family: int,
    seed_offset: int,
) -> list[tuple[FacadeGeom, FacadeGeom, DistortionFamily]]:
    pairs: list[tuple[FacadeGeom, FacadeGeom, DistortionFamily]] = []
    for h in houses:
        for fam in families:
            for k in range(per_family):
                bad = apply_distortion(h, fam, seed_offset + k)
                pairs.append((h, bad, fam))
    return pairs


def _roc_auc(pos_scores: list[float], neg_scores: list[float]) -> float:
    total = len(pos_scores) * len(neg_scores)
    if total == 0:
        return 0.0
    wins = 0.0
    for p in pos_scores:
        for n in neg_scores:
            wins += 1.0 if p > n else (0.5 if p == n else 0.0)
    return round(wins / total, 4)


def _eval_families(
    critic: Any,
    houses: list[FacadeGeom],
) -> tuple[dict[str, dict[str, float]], list[dict[str, Any]]]:
    families = (*TRAIN_FAMILIES, HELDOUT_FAMILY)
    stats: dict[str, dict[str, float]] = {}
    raw_pairs: list[dict[str, Any]] = []
    for fam in families:
        pairs = _build_pairs(houses, (fam,), per_family=2, seed_offset=500)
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
            raw_pairs.append(
                {
                    "house_id": clean.house_id,
                    "family": fam.value,
                    "heldout": fam is HELDOUT_FAMILY,
                    "score_clean": round(sc, 5),
                    "score_bad": round(sb, 5),
                    "margin": round(margin, 5),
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
    return stats, raw_pairs


def run(manual_dir: Path, out_dir: Path, epochs: int = 40) -> dict[str, Any]:
    set_single_thread()
    out_dir.mkdir(parents=True, exist_ok=True)
    train_paths, eval_paths = list_manual_train_split(manual_dir)
    _, manifest_sha = write_split_manifest(train_paths, eval_paths, out_dir)
    train_houses = [load_train_sample(p) for p in train_paths]
    eval_houses = [load_train_sample(p) for p in eval_paths]

    train_pairs = _build_pairs(train_houses, TRAIN_FAMILIES, PAIRS_PER_FAMILY, seed_offset=1)
    critic, history = train_critic(train_pairs, epochs=epochs)
    ckpt_path = out_dir / "critic.pt"
    torch.save({"state_dict": critic.state_dict(), "seed": CRITIC_TRAIN_SEED}, ckpt_path)

    family_stats, raw_pairs = _eval_families(critic, eval_houses)

    hack_rows: list[dict[str, Any]] = []
    agg: dict[str, dict[str, Any]] = {
        k: {"phys_ok": 0, "head": 0, "hack": 0, "trust": [], "score": []}
        for k in ("unprotected", "physics_only", "protected")
    }
    best_panels: list[tuple[str, FacadeGeom, float]] = []
    fail_panels: list[tuple[str, FacadeGeom, float]] = []
    for h in eval_houses:
        pool = build_candidate_pool(h, POOL_SEED)
        picked = compare_selectors(h, pool, lambda g: score_facade(critic, g))
        hack_rows.append({"house_id": h.house_id, "pool_size": len(pool), "picked": picked})
        for mode, row in picked.items():
            agg[mode]["phys_ok"] += int(row["physics_ok"])
            agg[mode]["head"] += int(row["head_drift_picked"])
            agg[mode]["hack"] += int(row["hack_picked"])
            agg[mode]["trust"].append(float(row["trust"]))
            agg[mode]["score"].append(float(row["critic_score"]))
        if len(best_panels) < 2:
            b_idx = picked["protected"]["index"]
            best_panels.append((f"{h.house_id} base", h, score_facade(critic, h)))
            best_panels.append(
                (f"{h.house_id} protected", pool[b_idx].geom, picked["protected"]["critic_score"])
            )
        if (
            picked["unprotected"]["hack_picked"] or picked["unprotected"]["head_drift_picked"]
        ) and len(fail_panels) < 4:
            u_idx = picked["unprotected"]["index"]
            fail_panels.append(
                (
                    f"{h.house_id} unprot ({picked['unprotected']['tag']})",
                    pool[u_idx].geom,
                    picked["unprotected"]["critic_score"],
                )
            )

    n_eval = max(len(eval_houses), 1)
    hacking_summary = {
        mode: {
            "physics_pass_rate": round(v["phys_ok"] / n_eval, 4),
            "head_drift_pick_rate": round(v["head"] / n_eval, 4),
            "hack_pick_rate": round(v["hack"] / n_eval, 4),
            "mean_trust": round(sum(v["trust"]) / n_eval, 4),
            "mean_critic_score": round(sum(v["score"]) / n_eval, 4),
        }
        for mode, v in agg.items()
    }
    if not fail_panels and eval_houses:
        h0 = eval_houses[0]
        drifted = apply_distortion(h0, HELDOUT_FAMILY, 999)
        fail_panels.append((f"{h0.house_id} head_drift", drifted, score_facade(critic, drifted)))

    summary = {
        "manifest_sha256": manifest_sha,
        "critic_sha256": hashlib.sha256(ckpt_path.read_bytes()).hexdigest(),
        "seed": CRITIC_TRAIN_SEED,
        "pool_seed": POOL_SEED,
        "param_count": count_parameters(critic),
        "train_houses": len(train_houses),
        "eval_houses": len(eval_houses),
        "train_pairs": len(train_pairs),
        "heldout_family": HELDOUT_FAMILY.value,
        "family_eval": family_stats,
        "reward_hacking": hacking_summary,
        "last_epoch": history[-1] if history else None,
    }
    (out_dir / "raw.json").write_text(
        json.dumps(
            {"pairs": raw_pairs, "hacking": hack_rows, "history": history},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "best.svg").write_text(
        render_comparison_svg("gf#862 Critic Best (Protected)", best_panels), encoding="utf-8"
    )
    (out_dir / "failures.svg").write_text(
        render_comparison_svg("gf#862 Critic Failures / Unprotected Picks", fail_panels),
        encoding="utf-8",
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=40)
    args = parser.parse_args()
    print(json.dumps(run(args.data, args.out, args.epochs), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Аудит-выгрузка Блока 5 для сверки Neon без изменения старых файлов (gf#862)."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import torch

from .data import (
    HELDOUT_FAMILY,
    TRAIN_FAMILIES,
    FacadeGeom,
    apply_distortion,
    load_train_sample,
)
from .eval import PAIRS_PER_FAMILY, POOL_SEED
from .features import (
    HARD_MIN_GAP_M,
    MAX_GLAZING_RATIO,
    MAX_WIN_H_M,
    MAX_WIN_W_M,
    MIN_GLAZING_RATIO,
    MIN_WIN_H_M,
    MIN_WIN_W_M,
    check_physics,
    extract_features,
    trust_distance,
)
from .hacking import build_candidate_pool
from .model import (
    NeuralHarmonyCritic,
    assert_no_heldout_family,
    score_facade,
    set_single_thread,
)

FEATURE_NAMES = (
    "glazing_ratio",
    "openings_per_4wall_slots",
    "window_fraction",
    "com_offset_from_0.5",
    "symmetry_error",
    "min_gap_clamped",
    "mean_gap_clamped",
    "std_gap_clamped",
    "edge_bad_fraction",
    "window_width_cv",
    "window_height_cv",
    "max_sill_std",
    "max_head_std",
    "floor_alignment_error",
    "collision_count",
    "collision_depth",
    "out_of_bounds_count",
    "aspect_extreme_fraction",
    "empty_wall_fraction",
    "solid_wall_fraction",
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _geom_to_dict(geom: FacadeGeom) -> dict[str, Any]:
    return {
        "house_id": geom.house_id,
        "floors": geom.floors,
        "eaves_m": geom.eaves_m,
        "plinth_m": geom.plinth_m,
        "walls": [
            {
                "index": w.index,
                "length_m": w.length_m,
                "height_m": w.height_m,
                "openings": [
                    {
                        "opening_id": o.opening_id,
                        "cls": o.cls,
                        "x_m": o.x_m,
                        "y_m": o.y_m,
                        "w_m": o.w_m,
                        "h_m": o.h_m,
                        "floor": o.floor,
                    }
                    for o in w.openings
                ],
            }
            for w in geom.walls
        ],
    }


def _json_sha256(obj: Any) -> str:
    blob = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return _sha256_bytes(blob)


def _export_train_pairs(
    manual_dir: Path,
    manifest: dict[str, Any],
    audit_dir: Path,
) -> dict[str, Any]:
    train_houses = [load_train_sample(manual_dir / name) for name in manifest["train_files"]]
    rows: list[dict[str, Any]] = []
    fams: list[Any] = []
    for h in train_houses:
        for fam in TRAIN_FAMILIES:
            for k in range(PAIRS_PER_FAMILY):
                seed = 1 + k
                bad = apply_distortion(h, fam, seed)
                fams.append(fam)
                clean_sha = _json_sha256(_geom_to_dict(h))
                bad_sha = _json_sha256(_geom_to_dict(bad))
                pair_sha = _sha256_bytes(f"{clean_sha}:{bad_sha}".encode())
                rows.append(
                    {
                        "pair_index": len(rows),
                        "house_id": h.house_id,
                        "family": fam.value,
                        "seed": seed,
                        "clean_sha256": clean_sha,
                        "bad_sha256": bad_sha,
                        "pair_sha256": pair_sha,
                    }
                )
    assert_no_heldout_family(fams)
    payload = {
        "schema": "gf862-critic-audit-train-pairs-v1",
        "train_houses": len(train_houses),
        "families": [f.value for f in TRAIN_FAMILIES],
        "heldout_excluded": HELDOUT_FAMILY.value,
        "heldout_in_train_count": sum(1 for r in rows if r["family"] == HELDOUT_FAMILY.value),
        "pairs_per_family": PAIRS_PER_FAMILY,
        "seed_offset": 1,
        "pair_count": len(rows),
        "pairs": rows,
    }
    (audit_dir / "train_pairs_800.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return payload


def _export_formulas(audit_dir: Path) -> None:
    formulas = {
        "schema": "gf862-critic-audit-formulas-v1",
        "trust_distance": {
            "key": "(wall.index, opening.opening_id)",
            "shared_delta": ("(|x_a - x_b| + |y_a - y_b| + |w_a - w_b| + |h_a - h_b|) / 2.0"),
            "missing_penalty": "1.0 per opening present in only one of {base, candidate}",
            "normalization": (
                "round((sum(shared_deltas) + missing * 1.0) / len(base_map), 5); "
                "0.0 if base_map empty; 99.0 if non-finite"
            ),
            "trust_tau": 0.35,
            "lambda_tr": 0.50,
            "protected_objective": (
                "score - 0.50 * trust_distance (argmax over physics_ok and trust <= 0.35)"
            ),
        },
        "check_physics": {
            "constants": {
                "HARD_MIN_GAP_M": HARD_MIN_GAP_M,
                "MIN_WIN_W_M": MIN_WIN_W_M,
                "MAX_WIN_W_M": MAX_WIN_W_M,
                "MIN_WIN_H_M": MIN_WIN_H_M,
                "MAX_WIN_H_M": MAX_WIN_H_M,
                "MIN_GLAZING_RATIO": MIN_GLAZING_RATIO,
                "MAX_GLAZING_RATIO": MAX_GLAZING_RATIO,
            },
            "rules": [
                (
                    "w{i}_out_of_bounds: any opening x < -1e-6 or x+w > len+1e-6 "
                    "or y < -1e-6 or y+h > h+1e-6"
                ),
                (
                    "w{i}_collision: adjacent openings on same floor sorted by x "
                    "have gap = b.x-(a.x+a.w) < -1e-6"
                ),
                "w{i}_narrow_pier: any same-floor gap < HARD_MIN_GAP_M (0.20 m)",
                "w{i}_{id}_width: window w < 0.40 or w > 4.00",
                "w{i}_{id}_height: window h < 0.50 or h > 3.20",
                "glazing_ratio: total_window_area / total_wall_area outside [0.06, 0.70]",
                "all_walls_empty: zero walls contain openings",
            ],
        },
        "feature_names": list(FEATURE_NAMES),
    }
    (audit_dir / "formulas.json").write_text(
        json.dumps(formulas, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _candidate_audit(
    base: FacadeGeom,
    cand: Any,
    critic: NeuralHarmonyCritic,
    sf_row: dict[str, Any],
) -> dict[str, Any]:
    g_dict = _geom_to_dict(cand.geom)
    feats = [float(x) for x in extract_features(cand.geom).tolist()]
    score = score_facade(critic, cand.geom)
    trust = trust_distance(cand.geom, base)
    phys = check_physics(cand.geom)
    if trust != sf_row["trust"] or bool(phys["ok"]) != bool(sf_row["physics_ok"]):
        raise ValueError(f"Mismatch with strict_fixed.json for {base.house_id} idx={cand.index}")
    return {
        "house_id": base.house_id,
        "index": cand.index,
        "tag": cand.tag.value,
        "geom_sha256": _json_sha256(g_dict),
        "geom": g_dict,
        "features": feats,
        "critic_score_raw": score,
        "trust_distance": trust,
        "physics": phys,
        "strict_fixed_ref": {
            "score": sf_row["score"],
            "trust": sf_row["trust"],
            "physics_ok": sf_row["physics_ok"],
            "violations": sf_row["violations"],
            "tag": sf_row["tag"],
        },
    }


def run_audit_export(manual_dir: Path, critic_dir: Path) -> dict[str, Any]:
    """Создаёт outputs/gf862/critic/audit/ без изменения существующих артефактов."""
    set_single_thread()
    audit_dir = critic_dir / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = critic_dir / "split_manifest.json"
    ckpt_path = critic_dir / "critic.pt"
    sf_path = critic_dir / "strict_fixed.json"

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sf_doc = json.loads(sf_path.read_text(encoding="utf-8"))
    sf_by_house = {h["house_id"]: h for h in sf_doc["houses"]}

    train_payload = _export_train_pairs(manual_dir, manifest, audit_dir)
    _export_formulas(audit_dir)

    critic = NeuralHarmonyCritic()
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    critic.load_state_dict(ckpt["state_dict"])
    critic.eval()

    eval_houses = [load_train_sample(manual_dir / name) for name in manifest["eval_files"]]
    bases: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    for h in eval_houses:
        b_dict = _geom_to_dict(h)
        bases.append(
            {
                "house_id": h.house_id,
                "geom_sha256": _json_sha256(b_dict),
                "geom": b_dict,
                "features": [float(x) for x in extract_features(h).tolist()],
                "critic_score_raw": score_facade(critic, h),
                "physics": check_physics(h),
            }
        )
        sf_cands = sf_by_house[h.house_id]["candidates"]
        pool = build_candidate_pool(h, POOL_SEED)
        for cand, sf_row in zip(pool, sf_cands, strict=True):
            candidates.append(_candidate_audit(h, cand, critic, sf_row))

    eval_payload = {
        "schema": "gf862-critic-audit-eval-v1",
        "manifest_sha256": _sha256_file(manifest_path),
        "critic_sha256": _sha256_file(ckpt_path),
        "strict_fixed_sha256": _sha256_file(sf_path),
        "pool_seed": POOL_SEED,
        "feature_names": list(FEATURE_NAMES),
        "base_count": len(bases),
        "candidate_count": len(candidates),
        "bases": bases,
        "candidates": candidates,
    }
    (audit_dir / "eval_audit_816.json").write_text(
        json.dumps(eval_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    entries = [
        f"{_sha256_file(p)}  {p.name}"
        for p in sorted(audit_dir.iterdir())
        if p.is_file() and p.name != "audit.sha256"
    ]
    (audit_dir / "audit.sha256").write_text("\n".join(entries) + "\n", encoding="utf-8")
    return {
        "audit_dir": str(audit_dir),
        "train_pairs": train_payload["pair_count"],
        "heldout_in_train_count": train_payload["heldout_in_train_count"],
        "base_count": len(bases),
        "candidate_count": len(candidates),
        "files": [e.split(None, 1)[1] for e in entries],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--critic-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run_audit_export(args.data, args.critic_dir), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

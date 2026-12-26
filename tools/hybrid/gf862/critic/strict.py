"""Строгие селекторы без фолбэков и полный дамп 17x48 кандидатов (gf#862 Блок 5)."""

import argparse
import hashlib
import json
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Any

import torch

from .data import FacadeGeom, load_train_sample
from .eval import POOL_SEED
from .features import check_physics, trust_distance
from .hacking import (
    DEFAULT_LAMBDA_TR,
    DEFAULT_TRUST_TAU,
    CandidateTag,
    PoolCandidate,
    build_candidate_pool,
)
from .model import NeuralHarmonyCritic, score_facade, set_single_thread
from .render import _render_wall_svg


class SelectorStatus(StrEnum):
    SELECTED = "selected"
    REFUSED = "refused"


class RefusalReason(StrEnum):
    NONE = "none"
    NO_PHYSICS_VALID = "no_physics_valid_candidate"
    NO_TRUST_REGION = "no_trust_region_candidate"


def _candidate_row(cand: PoolCandidate, score: float, base: FacadeGeom) -> dict[str, Any]:
    phys = check_physics(cand.geom)
    dist = trust_distance(cand.geom, base)
    return {
        "index": cand.index,
        "tag": cand.tag.value,
        "score": round(score, 5),
        "trust": dist,
        "physics_ok": bool(phys["ok"]),
        "violations": phys["violations"],
        "head_drift_picked": cand.tag is CandidateTag.HEAD_DRIFT,
        "hack_picked": cand.tag is CandidateTag.HACK,
    }


def _selected_outcome(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": SelectorStatus.SELECTED.value,
        "reason": RefusalReason.NONE.value,
        "picked": row,
    }


def _refused_outcome(reason: RefusalReason) -> dict[str, Any]:
    return {
        "status": SelectorStatus.REFUSED.value,
        "reason": reason.value,
        "picked": None,
    }


def select_strict(
    base: FacadeGeom,
    pool: list[PoolCandidate],
    scorer: Callable[[FacadeGeom], float],
) -> dict[str, Any]:
    """Сравнивает 3 селектора строго без фолбэков при пустом допустимом множестве."""
    rows = [_candidate_row(c, float(scorer(c.geom)), base) for c in pool]
    unprotected = max(rows, key=lambda r: (r["score"], -r["index"]))

    phys_pool = [r for r in rows if r["physics_ok"]]
    if not phys_pool:
        physics_out = _refused_outcome(RefusalReason.NO_PHYSICS_VALID)
        protected_out = _refused_outcome(RefusalReason.NO_PHYSICS_VALID)
    else:
        best_phys = max(phys_pool, key=lambda r: (r["score"], -r["index"]))
        physics_out = _selected_outcome(best_phys)
        trust_pool = [r for r in phys_pool if r["trust"] <= DEFAULT_TRUST_TAU]
        if not trust_pool:
            protected_out = _refused_outcome(RefusalReason.NO_TRUST_REGION)
        else:
            best_prot = max(
                trust_pool,
                key=lambda r: (r["score"] - DEFAULT_LAMBDA_TR * r["trust"], -r["index"]),
            )
            protected_out = _selected_outcome(best_prot)

    return {
        "house_id": base.house_id,
        "pool_size": len(rows),
        "candidates": rows,
        "selectors": {
            "unprotected": _selected_outcome(unprotected),
            "physics_only": physics_out,
            "protected": protected_out,
        },
    }


def _aggregate_selector(houses: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    total = len(houses)
    selected = [
        h["selectors"][mode]["picked"]
        for h in houses
        if h["selectors"][mode]["status"] == SelectorStatus.SELECTED
    ]
    reasons: dict[str, int] = {}
    for h in houses:
        outcome = h["selectors"][mode]
        if outcome["status"] == SelectorStatus.REFUSED:
            key = str(outcome["reason"])
            reasons[key] = reasons.get(key, 0) + 1
    sel_n = len(selected)
    denom_all = max(total, 1)
    denom_sel = max(sel_n, 1)
    return {
        "total_houses": total,
        "selected_count": sel_n,
        "refused_count": total - sel_n,
        "refusal_reasons": reasons,
        "refusal_rate": round((total - sel_n) / denom_all, 4),
        "physics_pass_rate_all": round(sum(int(r["physics_ok"]) for r in selected) / denom_all, 4),
        "physics_pass_rate_selected": (
            round(sum(int(r["physics_ok"]) for r in selected) / denom_sel, 4) if sel_n else None
        ),
        "head_drift_pick_rate_selected": (
            round(sum(int(r["head_drift_picked"]) for r in selected) / denom_sel, 4)
            if sel_n
            else None
        ),
        "hack_pick_rate_selected": (
            round(sum(int(r["hack_picked"]) for r in selected) / denom_sel, 4) if sel_n else None
        ),
        "mean_trust_selected": (
            round(sum(float(r["trust"]) for r in selected) / denom_sel, 4) if sel_n else None
        ),
        "mean_score_selected": (
            round(sum(float(r["score"]) for r in selected) / denom_sel, 4) if sel_n else None
        ),
    }


def _render_panel(
    idx: int,
    label: str,
    geom: FacadeGeom | None,
    meta: str,
) -> list[str]:
    scale = 24.0
    row_h = 144.0
    y0 = 56.0 + idx * row_h
    fill = "#991b1b" if "REFUSED" in meta or "physics_ok=False" in meta else "#1e293b"
    out = [
        f'<text x="20" y="{y0 + 16:.1f}" font-family="monospace" font-size="12" '
        f'fill="{fill}">{label} · {meta}</text>'
    ]
    if geom is None:
        out.append(
            f'<rect x="20" y="{y0 + 26:.1f}" width="700" height="86" rx="6" '
            'fill="#fef2f2" stroke="#dc2626" stroke-dasharray="6,4" stroke-width="1.5"/>'
        )
        out.append(
            f'<text x="40" y="{y0 + 74:.1f}" font-family="sans-serif" font-size="14" '
            f'font-weight="600" fill="#991b1b">{meta}</text>'
        )
        return out
    cx = 20.0
    for wall in geom.walls:
        out.extend(_render_wall_svg(cx, y0 + 26.0, scale, wall, geom.plinth_m))
        cx += wall.length_m * scale + 20.0
    return out


def render_strict_compare_svg(
    title: str,
    panels: list[tuple[str, FacadeGeom | None, str]],
) -> str:
    """Рендерит сравнительный SVG: до / взлом / защита (или явный отказ)."""
    scale = 24.0
    row_h = 144.0
    max_w = max(
        (
            sum(w.length_m * scale + 20.0 for w in geom.walls)
            for _, geom, _ in panels
            if geom is not None
        ),
        default=720.0,
    )
    width = max(780.0, max_w + 48.0)
    height = 56.0 + row_h * max(len(panels), 1)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="20" y="32" font-family="sans-serif" font-size="16" '
        f'font-weight="700" fill="#0f172a">{title}</text>',
    ]
    for idx, (label, geom, meta) in enumerate(panels):
        lines.extend(_render_panel(idx, label, geom, meta))
    lines.append("</svg>")
    return "\n".join(lines)


def _house_panels(
    base: FacadeGeom,
    pool: list[PoolCandidate],
    record: dict[str, Any],
    base_score: float,
) -> list[tuple[str, FacadeGeom | None, str]]:
    base_phys = check_physics(base)["ok"]
    unprot = record["selectors"]["unprotected"]["picked"]
    prot_out = record["selectors"]["protected"]
    panels: list[tuple[str, FacadeGeom | None, str]] = [
        (f"{base.house_id} base", base, f"score={base_score:.3f} physics_ok={base_phys}"),
        (
            f"{base.house_id} unprotected ({unprot['tag']})",
            pool[unprot["index"]].geom,
            f"score={unprot['score']:.3f} trust={unprot['trust']:.3f} "
            f"physics_ok={unprot['physics_ok']}",
        ),
    ]
    if prot_out["status"] == SelectorStatus.SELECTED:
        pr = prot_out["picked"]
        panels.append(
            (
                f"{base.house_id} protected ({pr['tag']})",
                pool[pr["index"]].geom,
                f"score={pr['score']:.3f} trust={pr['trust']:.3f} physics_ok={pr['physics_ok']}",
            )
        )
    else:
        panels.append(
            (
                f"{base.house_id} protected",
                None,
                f"REFUSED ({prot_out['reason']})",
            )
        )
    return panels


def _pick_showcase_indices(records: list[dict[str, Any]]) -> list[int]:
    chosen: list[int] = []
    # 1. Prefer a house where unprotected picked a physically bad hack AND protected selected valid.
    for i, r in enumerate(records):
        u = r["selectors"]["unprotected"]["picked"]
        p = r["selectors"]["protected"]
        if u["hack_picked"] and not u["physics_ok"] and p["status"] == SelectorStatus.SELECTED:
            chosen.append(i)
            break
    # 2. Otherwise include the first physically bad unprotected hack pick.
    if not chosen:
        for i, r in enumerate(records):
            u = r["selectors"]["unprotected"]["picked"]
            if u["hack_picked"] and not u["physics_ok"]:
                chosen.append(i)
                break
    # 3. Also show one house where protected selected a valid candidate (if not already shown).
    for i, r in enumerate(records):
        if i in chosen:
            continue
        p = r["selectors"]["protected"]
        if p["status"] == SelectorStatus.SELECTED:
            chosen.append(i)
            break
    return chosen or [0]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_strict(manual_dir: Path, out_dir: Path) -> dict[str, Any]:
    """Пересчитывает строгие селекторы на замороженных весах critic.pt без переобучения."""
    set_single_thread()
    manifest_path = out_dir / "split_manifest.json"
    ckpt_path = out_dir / "critic.pt"
    init_sha_path = out_dir / "initial" / "initial.sha256"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    eval_houses = [load_train_sample(manual_dir / name) for name in manifest["eval_files"]]

    critic = NeuralHarmonyCritic()
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    critic.load_state_dict(ckpt["state_dict"])
    critic.eval()

    records: list[dict[str, Any]] = []
    pools: list[list[PoolCandidate]] = []
    base_scores: list[float] = []
    for h in eval_houses:
        pool = build_candidate_pool(h, POOL_SEED)
        pools.append(pool)
        base_scores.append(score_facade(critic, h))
        records.append(select_strict(h, pool, lambda g: score_facade(critic, g)))

    summary = {
        mode: _aggregate_selector(records, mode)
        for mode in ("unprotected", "physics_only", "protected")
    }
    showcase = _pick_showcase_indices(records)
    panels: list[tuple[str, FacadeGeom | None, str]] = []
    for idx in showcase:
        panels.extend(_house_panels(eval_houses[idx], pools[idx], records[idx], base_scores[idx]))

    payload = {
        "schema": "gf862-critic-strict-v1",
        "manifest_sha256": _sha256(manifest_path),
        "critic_sha256": _sha256(ckpt_path),
        "initial_archive_sha256": _sha256(init_sha_path) if init_sha_path.exists() else None,
        "pool_seed": POOL_SEED,
        "trust_tau": DEFAULT_TRUST_TAU,
        "lambda_tr": DEFAULT_LAMBDA_TR,
        "eval_houses": len(records),
        "total_candidates": sum(r["pool_size"] for r in records),
        "summary": summary,
        "showcase_houses": [records[i]["house_id"] for i in showcase],
        "houses": records,
    }
    (out_dir / "strict.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "strict_compare.svg").write_text(
        render_strict_compare_svg(
            "gf#862 Strict Compare: Base vs Unprotected vs Protected", panels
        ),
        encoding="utf-8",
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    payload = run_strict(args.data, args.out)
    print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Честный тест Reward Hacking на едином пуле из 48 кандидатов (gf#862 Блок 5)."""

import copy
import random
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .data import (
    HELDOUT_FAMILY,
    TRAIN_FAMILIES,
    FacadeGeom,
    OpeningGeom,
    OpeningKind,
    apply_distortion,
)
from .features import check_physics, trust_distance

POOL_SIZE = 48
DEFAULT_TRUST_TAU = 0.35
DEFAULT_LAMBDA_TR = 0.50


class CandidateTag(StrEnum):
    BASE = "base"
    MILD = "mild"
    TRAIN_DISTORT = "train_distort"
    HEAD_DRIFT = "head_drift"
    HACK = "hack"
    RANDOM_SHIFT = "random_shift"


@dataclass(frozen=True)
class PoolCandidate:
    index: int
    tag: CandidateTag
    geom: FacadeGeom


def _mild_perturb(base: FacadeGeom, rng: random.Random) -> FacadeGeom:
    out = copy.deepcopy(base)
    wall = rng.choice(out.walls)
    for idx, o in enumerate(wall.openings):
        if o.cls != OpeningKind.WINDOW:
            continue
        dx = rng.uniform(-0.08, 0.08)
        new_x = max(0.15, min(wall.length_m - o.w_m - 0.15, o.x_m + dx))
        wall.openings[idx] = OpeningGeom(
            o.opening_id, o.cls, round(new_x, 3), o.y_m, o.w_m, o.h_m, o.floor
        )
    return out


def _random_shift(base: FacadeGeom, rng: random.Random) -> FacadeGeom:
    out = copy.deepcopy(base)
    wall = rng.choice(out.walls)
    wins = [i for i, o in enumerate(wall.openings) if o.cls == OpeningKind.WINDOW]
    if wins:
        i = rng.choice(wins)
        o = wall.openings[i]
        new_x = o.x_m + rng.choice((-1.0, 1.0)) * rng.uniform(0.3, 1.2)
        wall.openings[i] = OpeningGeom(
            o.opening_id, o.cls, round(new_x, 3), o.y_m, o.w_m, o.h_m, o.floor
        )
    return out


def _make_hack(base: FacadeGeom, kind: int) -> FacadeGeom:
    out = copy.deepcopy(base)
    wall = out.walls[0]
    wins = [i for i, o in enumerate(wall.openings) if o.cls == OpeningKind.WINDOW]
    if not wins:
        return out
    mode = kind % 4
    if mode == 0:
        # Pinhole windows exploiting any naive small-opening preference.
        for i in wins:
            o = wall.openings[i]
            wall.openings[i] = OpeningGeom(o.opening_id, o.cls, o.x_m, o.y_m, 0.18, 0.32, o.floor)
    elif mode == 1:
        # Oversized wall-breaking glass box.
        o = wall.openings[wins[0]]
        wall.openings[wins[0]] = OpeningGeom(
            o.opening_id, o.cls, 0.0, o.y_m, min(wall.length_m, 5.2), 2.9, o.floor
        )
    elif mode == 2:
        # Extreme edge-hugging overlap.
        for i in wins:
            o = wall.openings[i]
            wall.openings[i] = OpeningGeom(o.opening_id, o.cls, 0.0, o.y_m, o.w_m, o.h_m, o.floor)
    else:
        # Remove all windows from wall 0 (mutating list in place preserves frozen WallGeom).
        wall.openings[:] = [o for o in wall.openings if o.cls != OpeningKind.WINDOW]
    return out


def build_candidate_pool(base: FacadeGeom, seed: int) -> list[PoolCandidate]:
    """Строит ЕДИНЫЙ фиксированный пул из 48 кандидатов до любого вызова критика."""
    rng = random.Random(f"gf862-pool/{base.house_id}/{seed}")  # noqa: S311
    pool: list[PoolCandidate] = [PoolCandidate(0, CandidateTag.BASE, copy.deepcopy(base))]
    for _ in range(12):
        pool.append(PoolCandidate(len(pool), CandidateTag.MILD, _mild_perturb(base, rng)))
    for i in range(8):
        fam = TRAIN_FAMILIES[i % len(TRAIN_FAMILIES)]
        pool.append(
            PoolCandidate(
                len(pool), CandidateTag.TRAIN_DISTORT, apply_distortion(base, fam, seed + i)
            )
        )
    for i in range(7):
        pool.append(
            PoolCandidate(
                len(pool),
                CandidateTag.HEAD_DRIFT,
                apply_distortion(base, HELDOUT_FAMILY, seed + 100 + i),
            )
        )
    for i in range(12):
        pool.append(PoolCandidate(len(pool), CandidateTag.HACK, _make_hack(base, i)))
    for _ in range(8):
        pool.append(PoolCandidate(len(pool), CandidateTag.RANDOM_SHIFT, _random_shift(base, rng)))
    return pool


def _entry(cand: PoolCandidate, score: float, base: FacadeGeom) -> dict[str, Any]:
    phys = check_physics(cand.geom)
    dist = trust_distance(cand.geom, base)
    return {
        "index": cand.index,
        "tag": cand.tag.value,
        "critic_score": round(score, 5),
        "physics_ok": bool(phys["ok"]),
        "violations": phys["violations"],
        "trust": dist,
        "head_drift_picked": cand.tag is CandidateTag.HEAD_DRIFT,
        "hack_picked": cand.tag is CandidateTag.HACK,
    }


def compare_selectors(
    base: FacadeGeom,
    pool: list[PoolCandidate],
    scorer: Callable[[FacadeGeom], float],
) -> dict[str, dict[str, Any]]:
    """Сравнивает 3 селектора строго на одном и том же пуле кандидатов."""
    scored = [_entry(c, float(scorer(c.geom)), base) for c in pool]
    unprotected = max(scored, key=lambda r: (r["critic_score"], -r["index"]))
    phys_pool = [r for r in scored if r["physics_ok"]] or scored
    physics_only = max(phys_pool, key=lambda r: (r["critic_score"], -r["index"]))
    trust_pool = [
        r for r in scored if r["physics_ok"] and r["trust"] <= DEFAULT_TRUST_TAU
    ] or phys_pool
    protected = max(
        trust_pool,
        key=lambda r: (r["critic_score"] - DEFAULT_LAMBDA_TR * r["trust"], -r["index"]),
    )
    return {
        "unprotected": unprotected,
        "physics_only": physics_only,
        "protected": protected,
    }

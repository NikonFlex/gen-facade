"""Generation methods V, C, G, N, S for paired pilot #962."""

from __future__ import annotations

import random
from enum import StrEnum
from pathlib import Path

from tools.gf941.contracts import TARGET_USES, BridgeError, ModelKey, OpeningSpec, RefusalCode
from tools.gf941.loader import DEFAULT_PILOT_ROOT, _ensure_pilot_on_path, load_model_strict
from tools.gf941.panel_methods import mask_for_plan
from tools.gf941_night.sampling import _decode_tokens
from tools.gf941_rank.sampling import draw_rank_variant
from tools.gf941_variable.method_v import WALL_HEADER_TOKEN, build_span_token, draw_variable_v

REPO_ROOT = Path(__file__).resolve().parents[3]
MODELS_DIR = REPO_ROOT / "tmp/selection/outputs/gf862/models"
NICHE_WIDE = 2


class Method(StrEnum):
    """Supported pilot #962 methods."""

    V = "V"
    C = "C"
    G = "G"
    N = "N"
    S = "S"


def load():
    """Strictly load frozen Multi checkpoint on CPU."""
    return load_model_strict(MODELS_DIR / "multi.pt", ModelKey.MULTI.value, DEFAULT_PILOT_ROOT)


def _plan_limits(house: dict):
    _ensure_pilot_on_path(DEFAULT_PILOT_ROOT)
    from tools.hybrid.gf862.core import drawing, net

    batch = net.pack([(house, NICHE_WIDE)])
    limits = net.limits(batch, False)
    return limits, list(drawing.rows(house))


def _allowed_codes(limits, row_idx: int, no_zero: set[int], no_pair: set[int]) -> list[int]:
    max_lim = int(limits[0, row_idx, 0].item())
    allowed = list(range(max_lim + 1))
    if row_idx in no_zero and 0 in allowed:
        allowed.remove(0)
    if row_idx in no_pair and 2 in allowed:
        allowed.remove(2)
    return sorted(allowed)


def _require_allowed(allowed: list[int], row_idx: int, label: str) -> list[int]:
    if not allowed:
        raise BridgeError(
            RefusalCode.DAYLIGHT_CONFIG_INVALID,
            f"Empty allowed count set for {label} row {row_idx}",
        )
    return allowed


def _span_token(code: int, span: dict, limits, row_idx: int) -> list[int]:
    span_len = float(span["hi"]) - float(span["lo"])
    max_w_tok = int(limits[0, row_idx, 4].item())
    return build_span_token(code, span_len, max_w_tok)


DrawResult = tuple[list[list[int]], list[OpeningSpec], list[float]]


def _draw_g(model, house: dict, seed: int) -> DrawResult:
    c_tokens, _, _, _ = draw_rank_variant(
        model,
        house,
        seed=seed,
        mode=Method.C.value,
        niche=NICHE_WIDE,
        pilot_root=DEFAULT_PILOT_ROOT,
    )
    limits, row_meta = _plan_limits(house)
    if len(c_tokens) != len(row_meta):
        raise BridgeError(
            RefusalCode.PLAN_MISMATCH,
            f"G row count mismatch: {len(c_tokens)} != {len(row_meta)}",
        )
    tokens: list[list[int]] = []
    for r_idx, (_, _, sp) in enumerate(row_meta):
        if sp is None:
            tokens.append(list(WALL_HEADER_TOKEN))
            continue
        code = int(c_tokens[r_idx][0])
        row_tok = _span_token(code, sp, limits, r_idx)
        if row_tok[0] != code:
            raise BridgeError(
                RefusalCode.PLAN_MISMATCH,
                f"G count code mismatch at row {r_idx}: {row_tok[0]} != {code}",
            )
        tokens.append(row_tok)
    wins, belts = _decode_tokens(house, tokens, pilot_root=DEFAULT_PILOT_ROOT)
    return tokens, wins, belts


def _draw_n(house: dict, seed: int) -> tuple[list[list[int]], list[OpeningSpec], list[float]]:
    limits, row_meta = _plan_limits(house)
    no_zero, no_pair = mask_for_plan(house)
    rng = random.Random(seed)  # noqa: S311 - deterministic protocol sampler
    tokens: list[list[int]] = []
    for r_idx, (_, _, sp) in enumerate(row_meta):
        if sp is None:
            tokens.append(list(WALL_HEADER_TOKEN))
            continue
        allowed = _allowed_codes(limits, r_idx, no_zero, no_pair)
        if str(sp["use"]) in TARGET_USES and 0 in allowed and len(allowed) > 1:
            allowed.remove(0)
        code = rng.choice(_require_allowed(allowed, r_idx, Method.N.value))
        tokens.append(_span_token(code, sp, limits, r_idx))
    wins, belts = _decode_tokens(house, tokens, pilot_root=DEFAULT_PILOT_ROOT)
    return tokens, wins, belts


def _stratified_code(allowed: list[int], row_idx: int, seed0: int, attempt_idx: int) -> int:
    m = len(allowed)
    order = list(allowed)
    random.Random(f"{seed0}:{row_idx}:{attempt_idx // m}").shuffle(order)  # noqa: S311
    return order[attempt_idx % m]


def _draw_s(house: dict, seeds: list[int]) -> DrawResult:
    limits, row_meta = _plan_limits(house)
    no_zero, no_pair = mask_for_plan(house)
    seed0 = int(seeds[0])
    attempt_idx = len(seeds) - 1
    tokens: list[list[int]] = []
    for r_idx, (_, _, sp) in enumerate(row_meta):
        if sp is None:
            tokens.append(list(WALL_HEADER_TOKEN))
            continue
        allowed = _require_allowed(
            _allowed_codes(limits, r_idx, no_zero, no_pair), r_idx, Method.S.value
        )
        code = _stratified_code(allowed, r_idx, seed0, attempt_idx)
        tokens.append(_span_token(code, sp, limits, r_idx))
    wins, belts = _decode_tokens(house, tokens, pilot_root=DEFAULT_PILOT_ROOT)
    return tokens, wins, belts


def draw(
    model,
    house: dict,
    method: str,
    seeds: list[int],
) -> tuple[list[list[int]], list[OpeningSpec], list[float]]:
    """Run one pilot #962 method and return (tokens, wins, belts) without diagnostics."""
    if not seeds:
        raise ValueError("seeds must be non-empty")
    kind = Method(method)
    seed = int(seeds[-1])
    if kind is Method.V:
        tokens, wins, belts, _ = draw_variable_v(
            house, seed, niche=NICHE_WIDE, pilot_root=DEFAULT_PILOT_ROOT
        )
        return tokens, wins, belts
    if kind is Method.C:
        tokens, wins, belts, _ = draw_rank_variant(
            model,
            house,
            seed=seed,
            mode=Method.C.value,
            niche=NICHE_WIDE,
            pilot_root=DEFAULT_PILOT_ROOT,
        )
        return tokens, wins, belts
    if kind is Method.G:
        return _draw_g(model, house, seed)
    if kind is Method.N:
        return _draw_n(house, seed)
    return _draw_s(house, seeds)

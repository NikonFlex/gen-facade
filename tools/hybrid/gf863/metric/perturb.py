"""Детерминированные возмущения и 4 семейства архитектурных поломок (gf#863)."""

import copy
from typing import Any

import numpy

from .fgw import FLOOR_HEIGHT_M, RoomFunction

DELETION_FRACS = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
AXIS_JITTER_LEVELS_M = (0.0, 0.10, 0.25, 0.45, 0.70, 1.00)
HORIZON_BREAK_LEVELS_M = (0.0, 0.10, 0.20, 0.35, 0.50, 0.70)
RHYTHM_BREAK_LEVELS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
ROOM_SWAP_LEVELS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
NOISE_AMP_M = 0.02

LIVING_USES = frozenset(
    {RoomFunction.LIVING.value, RoomFunction.KITCHEN.value, RoomFunction.BEDROOM.value}
)


def cyclic_shift(walls: list[dict[str, Any]], k: int) -> list[dict[str, Any]]:
    """Циклический сдвиг списка стен на k позиций (без изменения окон)."""
    if not walls:
        return []
    n = len(walls)
    s = k % n
    return copy.deepcopy(walls[s:] + walls[:s])


def apply_noise_2cm(
    walls: list[dict[str, Any]], rng: numpy.random.Generator
) -> list[dict[str, Any]]:
    """Микро-шум [-0.02, +0.02] м по x, y окон с зажатием в границы стены/этажа."""
    out = copy.deepcopy(walls)
    for wall in out:
        w_len = float(wall["length"])
        for win in wall.get("windows", []):
            ww = float(win["w"])
            hh = float(win["h"])
            fl = int(win.get("floor", 0))
            dx = float(rng.uniform(-NOISE_AMP_M, NOISE_AMP_M))
            dy = float(rng.uniform(-NOISE_AMP_M, NOISE_AMP_M))
            win["x"] = float(numpy.clip(float(win["x"]) + dx, 0.0, max(0.0, w_len - ww)))
            f_lo = fl * FLOOR_HEIGHT_M
            f_hi = max(f_lo, (fl + 1) * FLOOR_HEIGHT_M - hh)
            win["y"] = float(numpy.clip(float(win["y"]) + dy, f_lo, f_hi))
    return out


def deletion_trajectory(
    walls: list[dict[str, Any]], rng: numpy.random.Generator
) -> list[dict[str, Any]]:
    """Вложенное удаление окон от 0% до 100% с шагом 10% (одна перестановка на дом)."""
    all_refs = [
        (wi, oi) for wi, wall in enumerate(walls) for oi in range(len(wall.get("windows", [])))
    ]
    n_tot = len(all_refs)
    perm = list(rng.permutation(n_tot)) if n_tot > 0 else []
    traj: list[dict[str, Any]] = []
    for frac in DELETION_FRACS:
        drop_n = int(round(frac * n_tot))
        dropped = {all_refs[idx] for idx in perm[:drop_n]}
        out = copy.deepcopy(walls)
        for wi, wall in enumerate(out):
            wall["windows"] = [
                win for oi, win in enumerate(wall.get("windows", [])) if (wi, oi) not in dropped
            ]
        traj.append({"level": float(frac), "dropped": drop_n, "total": n_tot, "walls": out})
    return traj


def axis_jitter_trajectory(
    walls: list[dict[str, Any]], rng: numpy.random.Generator
) -> list[dict[str, Any]]:
    """Нарастающий горизонтальный джиттер осей окон на одной траектории знаков."""
    signs = [
        [
            float(rng.choice([-1.0, 1.0])) * float(rng.uniform(0.6, 1.0))
            for _ in w.get("windows", [])
        ]
        for w in walls
    ]
    traj: list[dict[str, Any]] = []
    for amp in AXIS_JITTER_LEVELS_M:
        out = copy.deepcopy(walls)
        for wi, wall in enumerate(out):
            w_len = float(wall["length"])
            for oi, win in enumerate(wall.get("windows", [])):
                max_x = max(0.0, w_len - float(win["w"]))
                win["x"] = float(numpy.clip(float(win["x"]) + amp * signs[wi][oi], 0.0, max_x))
        traj.append({"level": float(amp), "walls": out})
    return traj


def horizon_break_trajectory(
    walls: list[dict[str, Any]], rng: numpy.random.Generator
) -> list[dict[str, Any]]:
    """Нарастающий знакопеременный дрейф верхов окон в пределах этажа."""
    _ = rng
    traj: list[dict[str, Any]] = []
    for amp in HORIZON_BREAK_LEVELS_M:
        out = copy.deepcopy(walls)
        for wall in out:
            by_floor: dict[int, list[dict[str, Any]]] = {}
            for win in wall.get("windows", []):
                by_floor.setdefault(int(win.get("floor", 0)), []).append(win)
            for fl, wins in by_floor.items():
                wins_sorted = sorted(wins, key=lambda o: float(o["x"]))
                f_lo = fl * FLOOR_HEIGHT_M
                for idx, win in enumerate(wins_sorted):
                    f_hi = max(f_lo, (fl + 1) * FLOOR_HEIGHT_M - float(win["h"]))
                    sign = 1.0 if idx % 2 == 0 else -1.0
                    win["y"] = float(numpy.clip(float(win["y"]) + sign * amp, f_lo, f_hi))
        traj.append({"level": float(amp), "walls": out})
    return traj


def rhythm_break_trajectory(
    walls: list[dict[str, Any]], rng: numpy.random.Generator
) -> list[dict[str, Any]]:
    """Слом шага/ритма: прогрессирующее стягивание части окон к краям стены."""
    _ = rng
    traj: list[dict[str, Any]] = []
    for strength in RHYTHM_BREAK_LEVELS:
        out = copy.deepcopy(walls)
        for wall in out:
            w_len = float(wall["length"])
            wins = sorted(wall.get("windows", []), key=lambda o: float(o["x"]))
            for idx, win in enumerate(wins):
                ww = float(win["w"])
                max_x = max(0.0, w_len - ww)
                target = 0.0 if idx % 2 == 0 else max_x
                win["x"] = float(
                    numpy.clip((1.0 - strength) * float(win["x"]) + strength * target, 0.0, max_x)
                )
        traj.append({"level": float(strength), "walls": out})
    return traj


def room_use_swap_trajectory(
    walls: list[dict[str, Any]], rng: numpy.random.Generator
) -> list[dict[str, Any]]:
    """Обмен функций окон между жилыми комнатами (living/kitchen/bedroom) и санузлом (bath)."""
    living_refs: list[tuple[int, int]] = []
    bath_refs: list[tuple[int, int]] = []
    for wi, wall in enumerate(walls):
        for oi, win in enumerate(wall.get("windows", [])):
            use_val = str(win.get("use") or RoomFunction.UNKNOWN.value).lower()
            if use_val in LIVING_USES:
                living_refs.append((wi, oi))
            elif use_val == RoomFunction.BATH.value:
                bath_refs.append((wi, oi))
    n_pairs = min(len(living_refs), len(bath_refs))
    if n_pairs == 0:
        return []
    l_perm = list(rng.permutation(len(living_refs)))[:n_pairs]
    b_perm = list(rng.permutation(len(bath_refs)))[:n_pairs]
    pairs = [(living_refs[li], bath_refs[bi]) for li, bi in zip(l_perm, b_perm, strict=True)]

    traj: list[dict[str, Any]] = []
    for frac in ROOM_SWAP_LEVELS:
        swap_k = int(round(frac * n_pairs))
        out = copy.deepcopy(walls)
        for (lw, lo), (bw, bo) in pairs[:swap_k]:
            u_l = out[lw]["windows"][lo].get("use")
            u_b = out[bw]["windows"][bo].get("use")
            out[lw]["windows"][lo]["use"] = u_b
            out[bw]["windows"][bo]["use"] = u_l
        traj.append(
            {"level": float(frac), "swapped_pairs": swap_k, "total_pairs": n_pairs, "walls": out}
        )
    return traj

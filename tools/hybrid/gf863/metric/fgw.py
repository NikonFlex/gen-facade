"""Чистый numpy Fused Gromov-Wasserstein на циклическом графе «План ↔ Стены» (gf#863)."""

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import numpy

FLOOR_HEIGHT_M = 3.0
WALL_MASS_SHARE = 0.25
WINDOW_MASS_SHARE = 0.75
FGW_ALPHA = 0.5
SINKHORN_EPS = 0.003
SINKHORN_MAX_ITER = 35
FW_MAX_ITER = 12
FW_TOL = 1e-7
EPS = 1e-12
LENGTH_NORM_SCALE_M = 20.0
FLOORS_NORM_SCALE = 4.0
WIDTH_ABS_SCALE_M = 4.0
HEIGHT_ABS_SCALE_M = 3.0
ASPECT_NORM_SCALE = 3.0
WEIGHT_GEOM = 0.60
WEIGHT_SHAPE = 0.15
WEIGHT_USE = 0.25
WALL_WINDOW_OFFSET = 0.15
WIN_SAME_WALL_OFFSET = 0.10
WIN_DIFF_WALL_OFFSET = 0.25
ALIGN_MIX = 1.0
MAX_FULL_SHIFT_WALLS = 8
UNKNOWN_USE_LABEL = "unknown"
OVAL_SHAPE_ALIAS = "oval"


class OpeningShape(StrEnum):
    """Нормализованные формы проёмов."""

    RECT = "rect"
    ROUND = "round"
    ARCH = "arch"
    SLOPE = "slope"


SHAPE_AREA_FACTOR: dict[OpeningShape, float] = {
    OpeningShape.RECT: 1.0,
    OpeningShape.ROUND: math.pi / 4.0,
    OpeningShape.ARCH: 0.9,
    OpeningShape.SLOPE: 0.8,
}


class RoomFunction(StrEnum):
    """Канонические функции помещений для межграфовой стоимости."""

    LIVING = "living"
    KITCHEN = "kitchen"
    BEDROOM = "bedroom"
    BATH = "bath"
    UNKNOWN = "unknown"


_KNOWN_SHAPES = {s.value: i for i, s in enumerate(OpeningShape)}
_KNOWN_USES = {u.value: i for i, u in enumerate(RoomFunction)}


@dataclass(frozen=True)
class HouseGraph:
    """Атрибутированный циклический граф дома (стены + окна)."""

    n_walls: int
    n_windows: int
    masses: numpy.ndarray
    cost_struct: numpy.ndarray
    is_wall: numpy.ndarray
    wall_feats: numpy.ndarray
    win_geom: numpy.ndarray
    shape_ids: numpy.ndarray
    use_ids: numpy.ndarray
    use_codes: tuple[str, ...]
    node_wall_idx: numpy.ndarray
    wall_sig: numpy.ndarray


def _canon_shape(raw: Any) -> int:
    key = str(raw or OpeningShape.RECT.value).lower()
    if key == OVAL_SHAPE_ALIAS:
        key = OpeningShape.ROUND.value
    return _KNOWN_SHAPES.get(key, _KNOWN_SHAPES[OpeningShape.RECT.value])


def _canon_use(raw: Any) -> tuple[int, str]:
    key = str(raw or RoomFunction.UNKNOWN.value).lower().strip()
    if key in _KNOWN_USES:
        return _KNOWN_USES[key], key
    return _KNOWN_USES[RoomFunction.UNKNOWN.value], RoomFunction.UNKNOWN.value


def _shape_factor(shape_id: int) -> float:
    return SHAPE_AREA_FACTOR[list(OpeningShape)[shape_id]]


def _cyclic_wall_dist(lengths: numpy.ndarray) -> numpy.ndarray:
    n_w = len(lengths)
    if n_w <= 1:
        return numpy.zeros((n_w, n_w), dtype=numpy.float64)
    idx = numpy.arange(n_w, dtype=numpy.float64)
    diff_i = numpy.abs(idx[:, None] - idx[None, :])
    d_hop = numpy.minimum(diff_i, n_w - diff_i) / max(1.0, n_w / 2.0)

    perim = float(numpy.sum(lengths))
    if perim <= EPS:
        return d_hop
    mids = numpy.cumsum(lengths) - 0.5 * lengths
    diff_s = numpy.abs(mids[:, None] - mids[None, :])
    d_arc = numpy.minimum(diff_s, perim - diff_s) / max(EPS, perim / 2.0)
    return 0.5 * d_hop + 0.5 * d_arc


def _normalize_weights(values: numpy.ndarray, total_share: float) -> numpy.ndarray:
    n = len(values)
    if n == 0:
        return values
    s = float(numpy.sum(values))
    if s > EPS:
        return (values / s) * total_share
    return numpy.full(n, total_share / n, dtype=numpy.float64)


def _extract_wall_windows(
    walls: list[dict[str, Any]],
) -> tuple[numpy.ndarray, numpy.ndarray, list[dict[str, Any]]]:
    lengths = numpy.array(
        [max(0.0, float(w.get("length", 0.0))) for w in walls], dtype=numpy.float64
    )
    floors = numpy.array([max(1, int(w.get("floors", 1))) for w in walls], dtype=numpy.float64)
    win_records: list[dict[str, Any]] = []
    for wi, wall in enumerate(walls):
        wall_len = max(float(lengths[wi]), 1e-6)
        wall_fl = int(floors[wi])
        wall_h = wall_fl * FLOOR_HEIGHT_M
        for win in wall.get("windows", []):
            x = float(win.get("x", 0.0))
            y = float(win.get("y", 0.0))
            ww = max(0.0, float(win.get("w", 0.0)))
            hh = max(0.0, float(win.get("h", 0.0)))
            fl = int(win.get("floor", 0))
            sh_id = _canon_shape(win.get("shape"))
            use_id, use_str = _canon_use(win.get("use"))
            area = ww * hh * _shape_factor(sh_id)
            head = y + hh
            cx = x + 0.5 * ww
            win_records.append(
                {
                    "wi": wi,
                    "wall_len": wall_len,
                    "wall_h": wall_h,
                    "cx": cx,
                    "head": head,
                    "u": numpy.clip(cx / wall_len, 0.0, 1.0),
                    "head_rel": numpy.clip(head / max(wall_h, 1e-6), 0.0, 1.0),
                    "head_floor": numpy.clip(
                        (head - fl * FLOOR_HEIGHT_M) / FLOOR_HEIGHT_M, 0.0, 1.0
                    ),
                    "w_norm": numpy.clip(ww / wall_len, 0.0, 1.0),
                    "w_abs": numpy.clip(ww / WIDTH_ABS_SCALE_M, 0.0, 1.0),
                    "h_norm": numpy.clip(hh / HEIGHT_ABS_SCALE_M, 0.0, 1.0),
                    "floor_rel": numpy.clip(fl / max(1.0, float(wall_fl)), 0.0, 1.0),
                    "aspect": numpy.clip((ww / max(hh, 1e-6)) / ASPECT_NORM_SCALE, 0.0, 1.0),
                    "shape_id": sh_id,
                    "use_id": use_id,
                    "use_str": use_str,
                    "area": area,
                }
            )
    return lengths, floors, win_records


def _build_struct_matrix(
    d_cyc: numpy.ndarray,
    lengths: numpy.ndarray,
    floors: numpy.ndarray,
    node_wall_idx: numpy.ndarray,
    win_records: list[dict[str, Any]],
) -> numpy.ndarray:
    n_w = len(lengths)
    n_m = len(win_records)
    n = n_w + n_m
    c_mat = numpy.zeros((n, n), dtype=numpy.float64)
    c_mat[:n_w, :n_w] = d_cyc
    if n_m == 0:
        return c_mat

    w_idx = node_wall_idx[n_w:]
    ww_cyc = d_cyc[:, w_idx]
    ww_cost = numpy.minimum(1.0, WALL_WINDOW_OFFSET + (1.0 - WALL_WINDOW_OFFSET) * ww_cyc)
    c_mat[:n_w, n_w:] = ww_cost
    c_mat[n_w:, :n_w] = ww_cost.T

    cx = numpy.array([r["cx"] for r in win_records], dtype=numpy.float64)
    head = numpy.array([r["head"] for r in win_records], dtype=numpy.float64)
    u = numpy.array([r["u"] for r in win_records], dtype=numpy.float64)
    h_rel = numpy.array([r["head_rel"] for r in win_records], dtype=numpy.float64)
    w_len = numpy.maximum(lengths[w_idx], 1.0)
    w_h = numpy.maximum(floors[w_idx] * FLOOR_HEIGHT_M, 1.0)

    pair_cyc = d_cyc[w_idx[:, None], w_idx[None, :]]
    same_wall = w_idx[:, None] == w_idx[None, :]
    dx_same = numpy.abs(cx[:, None] - cx[None, :]) / numpy.maximum(w_len[:, None], w_len[None, :])
    dy_same = numpy.abs(head[:, None] - head[None, :]) / numpy.maximum(w_h[:, None], w_h[None, :])
    cost_same = numpy.minimum(1.0, WIN_SAME_WALL_OFFSET + 0.45 * dx_same + 0.45 * dy_same)

    du = numpy.abs(u[:, None] - u[None, :])
    dh_rel = numpy.abs(h_rel[:, None] - h_rel[None, :])
    cost_diff = numpy.minimum(
        1.0, WIN_DIFF_WALL_OFFSET + 0.55 * pair_cyc + 0.10 * du + 0.10 * dh_rel
    )
    sub = numpy.where(same_wall, cost_same, cost_diff)
    numpy.fill_diagonal(sub, 0.0)
    c_mat[n_w:, n_w:] = sub
    return c_mat


def _empty_house_graph() -> HouseGraph:
    return HouseGraph(
        n_walls=1,
        n_windows=0,
        masses=numpy.array([1.0], dtype=numpy.float64),
        cost_struct=numpy.zeros((1, 1), dtype=numpy.float64),
        is_wall=numpy.array([True], dtype=bool),
        wall_feats=numpy.zeros((1, 3), dtype=numpy.float64),
        win_geom=numpy.zeros((1, 8), dtype=numpy.float64),
        shape_ids=numpy.zeros(1, dtype=numpy.int64),
        use_ids=numpy.full(1, _KNOWN_USES[RoomFunction.UNKNOWN.value], dtype=numpy.int64),
        use_codes=(RoomFunction.UNKNOWN.value,),
        node_wall_idx=numpy.zeros(1, dtype=numpy.int64),
        wall_sig=numpy.zeros((1, 3), dtype=numpy.float64),
    )


def build_graph(walls: list[dict[str, Any]]) -> HouseGraph:
    """Строит циклический атрибутированный граф дома из списка стен формата decode."""
    if not walls:
        return _empty_house_graph()
    lengths, floors, win_records = _extract_wall_windows(walls)
    n_w = len(walls)
    n_m = len(win_records)
    n = n_w + n_m

    wall_areas = lengths * floors * FLOOR_HEIGHT_M
    glaz_by_wall = numpy.zeros(n_w, dtype=numpy.float64)
    for rec in win_records:
        glaz_by_wall[rec["wi"]] += rec["area"]
    glaz_ratio = numpy.clip(glaz_by_wall / numpy.maximum(wall_areas, 1e-6), 0.0, 1.0)
    wall_sig = numpy.column_stack(
        [
            glaz_ratio,
            numpy.clip(lengths / LENGTH_NORM_SCALE_M, 0.0, 1.0),
            numpy.clip(floors / FLOORS_NORM_SCALE, 0.0, 1.0),
        ]
    )

    wall_share = WALL_MASS_SHARE if n_m > 0 else 1.0
    p_walls = _normalize_weights(wall_areas, wall_share)
    if n_m > 0:
        win_areas = numpy.array([r["area"] for r in win_records], dtype=numpy.float64)
        p_wins = _normalize_weights(win_areas, WINDOW_MASS_SHARE)
        masses = numpy.concatenate([p_walls, p_wins])
    else:
        masses = p_walls
    masses = masses / float(numpy.sum(masses))

    is_wall = numpy.zeros(n, dtype=bool)
    is_wall[:n_w] = True
    node_wall_idx = numpy.zeros(n, dtype=numpy.int64)
    node_wall_idx[:n_w] = numpy.arange(n_w, dtype=numpy.int64)
    if n_m > 0:
        node_wall_idx[n_w:] = numpy.array([r["wi"] for r in win_records], dtype=numpy.int64)

    wall_feats = numpy.zeros((n, 3), dtype=numpy.float64)
    wall_feats[:n_w] = wall_sig
    win_geom = numpy.zeros((n, 8), dtype=numpy.float64)
    shape_ids = numpy.zeros(n, dtype=numpy.int64)
    use_ids = numpy.full(n, _KNOWN_USES[RoomFunction.UNKNOWN.value], dtype=numpy.int64)
    use_codes_list = [RoomFunction.UNKNOWN.value] * n
    for idx, rec in enumerate(win_records, start=n_w):
        win_geom[idx] = [
            rec["u"],
            rec["head_floor"],
            rec["head_rel"],
            rec["w_norm"],
            rec["w_abs"],
            rec["h_norm"],
            rec["floor_rel"],
            rec["aspect"],
        ]
        shape_ids[idx] = rec["shape_id"]
        use_ids[idx] = rec["use_id"]
        use_codes_list[idx] = rec["use_str"]

    d_cyc = _cyclic_wall_dist(lengths)
    c_mat = _build_struct_matrix(d_cyc, lengths, floors, node_wall_idx, win_records)
    return HouseGraph(
        n_walls=n_w,
        n_windows=n_m,
        masses=masses,
        cost_struct=c_mat,
        is_wall=is_wall,
        wall_feats=wall_feats,
        win_geom=win_geom,
        shape_ids=shape_ids,
        use_ids=use_ids,
        use_codes=tuple(use_codes_list),
        node_wall_idx=node_wall_idx,
        wall_sig=wall_sig,
    )


def _feature_cost_matrix(g_a: HouseGraph, g_b: HouseGraph) -> numpy.ndarray:
    n_a, n_b = len(g_a.masses), len(g_b.masses)
    m_mat = numpy.ones((n_a, n_b), dtype=numpy.float64)

    wa = g_a.is_wall
    wb = g_b.is_wall
    # Стена-стена.
    if numpy.any(wa) and numpy.any(wb):
        fa = g_a.wall_feats[wa]
        fb = g_b.wall_feats[wb]
        dw = (
            0.50 * numpy.abs(fa[:, None, 0] - fb[None, :, 0])
            + 0.25 * numpy.abs(fa[:, None, 1] - fb[None, :, 1])
            + 0.25 * numpy.abs(fa[:, None, 2] - fb[None, :, 2])
        )
        m_mat[numpy.ix_(wa, wb)] = dw

    # Окно-окно (0.60 геометрия + 0.15 форма + 0.25 функция комнаты = 1.00).
    oa = ~wa
    ob = ~wb
    if numpy.any(oa) and numpy.any(ob):
        ga = g_a.win_geom[oa]
        gb = g_b.win_geom[ob]
        d_geom = numpy.mean(numpy.abs(ga[:, None, :] - gb[None, :, :]), axis=2)
        d_shape = (g_a.shape_ids[oa, None] != g_b.shape_ids[None, ob]).astype(numpy.float64)
        d_use = (g_a.use_ids[oa, None] != g_b.use_ids[None, ob]).astype(numpy.float64)
        m_mat[numpy.ix_(oa, ob)] = (
            WEIGHT_GEOM * d_geom + WEIGHT_SHAPE * d_shape + WEIGHT_USE * d_use
        )
    return numpy.clip(m_mat, 0.0, 1.0)


def project_transport_plan(
    pi: numpy.ndarray, p_a: numpy.ndarray, p_b: numpy.ndarray
) -> numpy.ndarray:
    """Детерминированная симметричная проекция плана на многогранник Π(p_a, p_b)."""
    cur = numpy.maximum(pi.astype(numpy.float64, copy=True), 0.0)
    r_sum = cur.sum(axis=1)
    c_sum = cur.sum(axis=0)
    r_scale = numpy.minimum(1.0, p_a / numpy.maximum(r_sum, 1e-300))
    c_scale = numpy.minimum(1.0, p_b / numpy.maximum(c_sum, 1e-300))
    cur = cur * numpy.minimum(r_scale[:, None], c_scale[None, :])
    err_r = numpy.maximum(p_a - cur.sum(axis=1), 0.0)
    err_c = numpy.maximum(p_b - cur.sum(axis=0), 0.0)
    rem = float(numpy.sum(err_r))
    if rem > 1e-15:
        cur = cur + numpy.outer(err_r, err_c) / rem
    return cur


def _sinkhorn_log(cost: numpy.ndarray, p_a: numpy.ndarray, p_b: numpy.ndarray) -> numpy.ndarray:
    """Быстрый симметричный Sinkhorn в области масштабирования с проекцией на Π(p_a, p_b)."""
    c_min = float(cost.min())
    k_mat = numpy.exp(-numpy.clip((cost - c_min) / SINKHORN_EPS, 0.0, 60.0))
    k_t = k_mat.T
    u = numpy.ones_like(p_a)
    v = numpy.ones_like(p_b)
    for it in range(SINKHORN_MAX_ITER):
        u_raw = p_a / (k_mat @ v + 1e-300)
        v_raw = p_b / (k_t @ u + 1e-300)
        u_new = numpy.sqrt(u * u_raw + 1e-300)
        v_new = numpy.sqrt(v * v_raw + 1e-300)
        if it % 5 == 4:
            err_u = float((numpy.abs(u_raw - u) / (u + 1e-12)).max())
            err_v = float((numpy.abs(v_raw - v) / (v + 1e-12)).max())
            if (err_u if err_u > err_v else err_v) < 1e-5:
                u, v = u_new, v_new
                break
        u, v = u_new, v_new
    pi = (u[:, None] * k_mat) * v[None, :]
    return project_transport_plan(pi, p_a, p_b)


def _fgw_objective(
    pi: numpy.ndarray,
    m_mat: numpy.ndarray,
    c_a: numpy.ndarray,
    c_b: numpy.ndarray,
    const_q: numpy.ndarray,
    alpha: float,
) -> tuple[float, float, float]:
    lin_term = float(numpy.sum(m_mat * pi))
    quad_term = float(numpy.sum(const_q * pi) - 2.0 * numpy.sum((c_a @ pi @ c_b.T) * pi))
    quad_term = max(0.0, quad_term)
    total = (1.0 - alpha) * lin_term + alpha * quad_term
    return max(0.0, total), lin_term, quad_term


def _cyclic_shift_candidates(g_a: HouseGraph, g_b: HouseGraph) -> list[float]:
    n_shifts = max(g_a.n_walls, g_b.n_walls)
    if n_shifts <= 1:
        return [0.0]
    pos_a = numpy.arange(g_a.n_walls, dtype=numpy.float64) / g_a.n_walls
    pos_b = numpy.arange(g_b.n_walls, dtype=numpy.float64) / g_b.n_walls
    sig_d = numpy.mean(numpy.abs(g_a.wall_sig[:, None, :] - g_b.wall_sig[None, :, :]), axis=2)
    scores: list[tuple[float, float]] = []
    for k in range(n_shifts):
        off = float(k) / n_shifts
        dp = numpy.abs(pos_a[:, None] - ((pos_b[None, :] + off) % 1.0))
        d_circ = numpy.minimum(dp, 1.0 - dp)
        scores.append((float(numpy.sum(sig_d * numpy.exp(-6.0 * d_circ))), off))
    best = min(s for s, _ in scores)
    return [off for s, off in scores if s <= best + 1e-6][:MAX_FULL_SHIFT_WALLS]


def _init_coupling(
    g_a: HouseGraph, g_b: HouseGraph, m_mat: numpy.ndarray, offset: float
) -> numpy.ndarray:
    pos_a = g_a.node_wall_idx.astype(numpy.float64) / max(1, g_a.n_walls)
    pos_b = ((g_b.node_wall_idx.astype(numpy.float64) / max(1, g_b.n_walls)) + offset) % 1.0
    dp = numpy.abs(pos_a[:, None] - pos_b[None, :])
    d_circ = numpy.minimum(dp, 1.0 - dp)
    hint = m_mat + 0.5 * d_circ
    return _sinkhorn_log(hint, g_a.masses, g_b.masses)


def _solve_from_init(
    pi0: numpy.ndarray,
    m_mat: numpy.ndarray,
    c_a: numpy.ndarray,
    c_b: numpy.ndarray,
    p_a: numpy.ndarray,
    p_b: numpy.ndarray,
    alpha: float,
) -> tuple[float, float, float, numpy.ndarray]:
    const_q = ((c_a * c_a) @ p_a)[:, None] + ((c_b * c_b) @ p_b)[None, :]
    pi = pi0
    cur_f, cur_lin, cur_quad = _fgw_objective(pi, m_mat, c_a, c_b, const_q, alpha)
    for _ in range(FW_MAX_ITER):
        grad_q = 2.0 * (const_q - 2.0 * (c_a @ pi @ c_b.T))
        grad = (1.0 - alpha) * m_mat + alpha * grad_q
        t_plan = _sinkhorn_log(grad, p_a, p_b)
        diff = t_plan - pi
        lin_d = (1.0 - alpha) * float(numpy.sum(m_mat * diff))
        cq_d = float(numpy.sum(const_q * diff))
        cross_pd = float(numpy.sum((c_a @ pi @ c_b.T) * diff))
        cross_dd = float(numpy.sum((c_a @ diff @ c_b.T) * diff))
        b = lin_d + alpha * (cq_d - 4.0 * cross_pd)
        a = -2.0 * alpha * cross_dd
        candidates = [1.0]
        if a > 1e-15:
            candidates.append(float(numpy.clip(-b / (2.0 * a), 0.0, 1.0)))
        best_f, best_pi, best_lin, best_quad = cur_f, pi, cur_lin, cur_quad
        for gamma in candidates:
            if gamma <= 0.0:
                continue
            cand_pi = project_transport_plan(pi + gamma * diff, p_a, p_b)
            f_val, l_val, q_val = _fgw_objective(cand_pi, m_mat, c_a, c_b, const_q, alpha)
            if f_val < best_f:
                best_f, best_pi, best_lin, best_quad = f_val, cand_pi, l_val, q_val
        if cur_f - best_f <= FW_TOL:
            break
        cur_f, pi, cur_lin, cur_quad = best_f, best_pi, best_lin, best_quad
    return cur_f, cur_lin, cur_quad, pi


def fgw_details(
    walls_a: list[dict[str, Any]],
    walls_b: list[dict[str, Any]],
    alpha: float = FGW_ALPHA,
) -> dict[str, Any]:
    """Считает FGW и возвращает диагностику (линейная/квадратичная части, сдвиг, маргинали)."""
    g_a = build_graph(walls_a)
    g_b = build_graph(walls_b)
    m_mat = _feature_cost_matrix(g_a, g_b)
    offsets = _cyclic_shift_candidates(g_a, g_b)
    best: dict[str, Any] | None = None
    for off in offsets:
        pi0 = _init_coupling(g_a, g_b, m_mat, off)
        total, lin_t, quad_t, pi = _solve_from_init(
            pi0, m_mat, g_a.cost_struct, g_b.cost_struct, g_a.masses, g_b.masses, alpha
        )
        if best is None or total < best["distance"]:
            marg_err = max(
                float(numpy.max(numpy.abs(pi.sum(axis=1) - g_a.masses))),
                float(numpy.max(numpy.abs(pi.sum(axis=0) - g_b.masses))),
            )
            best = {
                "distance": float(total),
                "linear_term": float(lin_t),
                "quad_term": float(quad_t),
                "best_shift_frac": float(off),
                "marginal_err": float(marg_err),
                "n_a": int(len(g_a.masses)),
                "n_b": int(len(g_b.masses)),
                "walls_a": int(g_a.n_walls),
                "walls_b": int(g_b.n_walls),
                "windows_a": int(g_a.n_windows),
                "windows_b": int(g_b.n_windows),
            }
    if best is None:
        raise RuntimeError("No cyclic shift candidates evaluated for FGW")
    return best


def distance(walls_a: list[dict[str, Any]], walls_b: list[dict[str, Any]]) -> float:
    """Публичный API: FGW-расстояние между двумя домами формата gf862.core.drawing.decode."""
    return float(fgw_details(walls_a, walls_b)["distance"])

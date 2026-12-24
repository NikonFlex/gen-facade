"""Кодирование графа комнат, стен и базовых окон из v2/graph.mjs в тензоры PyTorch."""

import math
from typing import Any

import torch

from tools.hybrid.gf861.v3 import policy_dsl

ROOM_TYPES = ("living", "bedroom", "kitchen", "bath", "storage")
OUTLINES = ("bar", "wing", "court", "t", "bay", "annex")
ORIENTATIONS = ("street", "garden", "side")

ROOM_FEAT_DIM = 24
REL_DIM = 5
GLOBAL_FEAT_DIM = 16
WIN_FEAT_DIM = 16
ADJ_EPS = 0.15


def _box_touches(a: list[float], b: list[float]) -> bool:
    if len(a) != 4 or len(b) != 4:
        return False
    x_gap = max(a[0], b[0]) - min(a[2], b[2])
    y_gap = max(a[1], b[1]) - min(a[3], b[3])
    return x_gap <= ADJ_EPS and y_gap <= ADJ_EPS


def _room_vector(room: dict[str, Any]) -> list[float]:
    rtype = room.get("type", "other")
    type_oh = [1.0 if rtype == t else 0.0 for t in ROOM_TYPES]
    type_oh.append(1.0 if rtype not in ROOM_TYPES else 0.0)

    box = room.get("box", [0.0, 0.0, 0.0, 0.0])
    center = room.get("center", [0.0, 0.0])
    walls = room.get("walls", [])
    total_len = sum(float(w.get("length", 0.0)) for w in walls)
    orient_set = {w.get("orientation") for w in walls}
    neigh_set = {nid for w in walls for nid in w.get("neighbours", [])}
    wins = [win for w in walls for win in w.get("windows", [])]
    mean_w = sum(float(w["width"]) for w in wins) / len(wins) if wins else 0.0
    win_area = sum(float(w["width"]) * max(0.0, float(w["t"]) - float(w["b"])) for w in wins)

    vec = [
        *type_oh,
        float(room.get("floor", 1)) / 2.0,
        float(room.get("area", 0.0)) / 40.0,
        float(center[0]) / 20.0,
        float(center[1]) / 20.0,
        max(0.0, float(box[2]) - float(box[0])) / 20.0,
        max(0.0, float(box[3]) - float(box[1])) / 20.0,
        len(walls) / 4.0,
        total_len / 20.0,
        1.0 if "street" in orient_set else 0.0,
        1.0 if "garden" in orient_set else 0.0,
        1.0 if ORIENTATIONS[2] in orient_set else 0.0,
        1.0 if not walls else 0.0,
        1.0 if neigh_set else 0.0,
        len(neigh_set) / 4.0,
        len(wins) / 6.0,
        mean_w / 3.0,
        win_area / 12.0,
        1.0 if len(wins) >= 2 else 0.0,
    ]
    if len(vec) != ROOM_FEAT_DIM:
        raise ValueError(f"Expected {ROOM_FEAT_DIM} room features, got {len(vec)}")
    return vec


def _relation_matrix(rooms: list[dict[str, Any]]) -> torch.Tensor:
    n = len(rooms)
    rel = torch.zeros((n, n, REL_DIM), dtype=torch.float32)
    wall_sets = [{w.get("wall") for w in r.get("walls", [])} for r in rooms]
    neigh_sets = [
        {nid for w in r.get("walls", []) for nid in w.get("neighbours", [])} for r in rooms
    ]
    for i, ri in enumerate(rooms):
        for j, rj in enumerate(rooms):
            same_floor = float(ri.get("floor") == rj.get("floor"))
            same_wall = float(bool(wall_sets[i] & wall_sets[j]))
            adj = float(same_floor > 0 and _box_touches(ri.get("box", []), rj.get("box", [])))
            shared_n = float(bool(neigh_sets[i] & neigh_sets[j]))
            self_loop = float(i == j)
            rel[i, j] = torch.tensor(
                [same_floor, same_wall, adj, shared_n, self_loop], dtype=torch.float32
            )
    return rel


def _global_vector(graph: dict[str, Any], num_wins: int) -> list[float]:
    outline = graph.get("outline", "bar")
    outline_oh = [1.0 if outline == o else 0.0 for o in OUTLINES]
    az_deg = float(graph.get("azimuth") or 0.0)
    az_rad = math.radians(az_deg)
    doors = graph.get("doors", [])
    num_doors = sum(len(row) for row in doors if isinstance(row, list))
    vec = [
        *outline_oh,
        float(graph.get("floors", 1)) / 2.0,
        len(graph.get("rooms", [])) / 16.0,
        len(graph.get("walls", [])) / 8.0,
        len(graph.get("neighbours", [])) / 4.0,
        math.sin(az_rad),
        math.cos(az_rad),
        1.0 if policy_dsl.graph_has_wings(graph) else 0.0,
        num_doors / 4.0,
        num_wins / 20.0,
        policy_dsl.graph_eave(graph) / 10.0,
    ]
    if len(vec) != GLOBAL_FEAT_DIM:
        raise ValueError(f"Expected {GLOBAL_FEAT_DIM} global features, got {len(vec)}")
    return vec


def _encode_windows(
    graph: dict[str, Any],
) -> tuple[list[dict[str, Any]], torch.Tensor, torch.Tensor]:
    state = policy_dsl.OpState.from_graph(graph)
    eligible = {(c.room, c.floor, c.wall, c.ordinal, c.action) for c in state.candidates()}
    meta: list[dict[str, Any]] = []
    feats: list[list[float]] = []
    room_indices: list[int] = []
    for r_idx, room in enumerate(graph.get("rooms", [])):
        room_win_count = sum(len(w.get("windows", [])) for w in room.get("walls", []))
        for wall in room.get("walls", []):
            w_from = float(wall.get("from", 0.0))
            w_to = float(wall.get("to", 1.0))
            span = max(0.5, w_to - w_from)
            orient = wall.get("orientation", "side")
            orient_oh = [1.0 if orient == o else 0.0 for o in ORIENTATIONS]
            has_n = 1.0 if wall.get("neighbours") else 0.0
            for win in wall.get("windows", []):
                ordinal = int(win["ordinal"])
                rid = room["id"]
                floor = int(room["floor"])
                w_idx = int(wall["wall"])
                meta.append(
                    {
                        "room": rid,
                        "floor": floor,
                        "wall": w_idx,
                        "ordinal": ordinal,
                        "room_idx": r_idx,
                    }
                )
                room_indices.append(r_idx)
                u_rel = (float(win["u"]) - w_from) / span
                vec = [
                    w_idx / 8.0,
                    floor / 2.0,
                    ordinal / 4.0,
                    u_rel,
                    float(win["width"]) / 3.0,
                    float(win["b"]) / 6.0,
                    float(win["t"]) / 6.0,
                    span / 20.0,
                    *orient_oh,
                    has_n,
                    1.0 if (rid, floor, w_idx, ordinal, "shift_neg") in eligible else 0.0,
                    1.0 if (rid, floor, w_idx, ordinal, "shift_pos") in eligible else 0.0,
                    1.0 if (rid, floor, w_idx, ordinal, "split") in eligible else 0.0,
                    min(1.0, room_win_count / 4.0),
                ]
                if len(vec) != WIN_FEAT_DIM:
                    raise ValueError(f"Expected {WIN_FEAT_DIM} window features, got {len(vec)}")
                feats.append(vec)
    if feats:
        win_feats = torch.tensor(feats, dtype=torch.float32)
        win_room_idx = torch.tensor(room_indices, dtype=torch.long)
    else:
        win_feats = torch.zeros((0, WIN_FEAT_DIM), dtype=torch.float32)
        win_room_idx = torch.zeros((0,), dtype=torch.long)
    return meta, win_feats, win_room_idx


def encode_graph(graph: dict[str, Any]) -> dict[str, Any]:
    rooms = graph.get("rooms", [])
    if not rooms:
        raise ValueError("graph.rooms must be non-empty")
    room_feats = torch.tensor([_room_vector(r) for r in rooms], dtype=torch.float32)
    rel_bias = _relation_matrix(rooms)
    windows, win_feats, win_room_idx = _encode_windows(graph)
    global_feats = torch.tensor(_global_vector(graph, len(windows)), dtype=torch.float32)
    return {
        "room_feats": room_feats,
        "rel_bias": rel_bias,
        "global_feats": global_feats,
        "windows": windows,
        "win_feats": win_feats,
        "win_room_idx": win_room_idx,
    }

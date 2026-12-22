"""Извлечение признаков дома и действия для моделей gf#782 (только исходные файлы)."""

import json
import math
import tomllib
from dataclasses import dataclass
from enum import Enum, StrEnum
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().with_name("train.toml")


class Goal(Enum):
    LIGHT = "light"
    PRIVACY = "privacy"
    BALANCE = "balance"


class Split(Enum):
    TRAIN = "train"
    DEV = "dev"
    TEST = "test"


class Method(StrEnum):
    MLP1 = "mlp1"
    MLP2 = "mlp2"


class FeatureSet(StrEnum):
    SIMPLE = "simple"
    MARGINS = "margins"


GOALS = (Goal.LIGHT, Goal.PRIVACY, Goal.BALANCE)
METHODS = (Method.MLP1, Method.MLP2)
METHOD_FEATURES = {
    Method.MLP1: FeatureSet.SIMPLE,
    Method.MLP2: FeatureSet.MARGINS,
}
OUTLINE_KINDS = ("annex", "bar", "bay", "court", "t", "wing")
FIXED_USES = frozenset({"living", "bath"})
WINDOW_KIND = "window"
STREET_ROLE = "street"
LIVING_USE = "living"
BEDROOM_USE = "bedroom"


def load_config(path: Path = CONFIG_PATH) -> dict:
    with path.open("rb") as handle:
        return tomllib.load(handle)


@dataclass(frozen=True)
class OpeningInfo:
    wall: int
    floor: int
    u: float
    width: float
    height: float
    kind: str
    role: str
    room_use: str
    room_from: float
    room_to: float


@dataclass(frozen=True)
class HouseContext:
    simple_base: tuple[float, ...]
    wall_lengths: tuple[float, ...]
    openings: tuple[OpeningInfo, ...]
    quality_ratios: tuple[float, ...]
    living_floor_area: float
    street_bedroom_rays_share: float
    street_std_mixed_axis_frac: float


def _wall_lengths(plan: dict) -> tuple[float, ...]:
    pts = plan["pts"]
    count = len(pts)
    lengths = []
    for idx in range(count):
        x1, y1 = pts[idx]
        x2, y2 = pts[(idx + 1) % count]
        lengths.append(math.hypot(x2 - x1, y2 - y1))
    return tuple(lengths)


def _opening_floor(opening: dict, level: float, floors: int) -> int:
    raw = int(opening["b"] // level) + 1 if level > 0 else 1
    return max(1, min(floors, raw))


def _match_room(
    rooms: list[dict],
    wall: int,
    floor: int,
    span: tuple[float, float, float],
) -> dict:
    lo, hi, eps = span
    hits = [
        room
        for room in rooms
        if room["wall"] == wall
        and room["floor"] == floor
        and lo >= float(room["from"]) - eps
        and hi <= float(room["to"]) + eps
    ]
    if len(hits) != 1:
        raise ValueError(
            f"Opening [{lo:.3f}, {hi:.3f}] on wall={wall} floor={floor} matched {len(hits)} rooms"
        )
    return hits[0]


def _extract_openings(proj_in: dict, room_eps: float) -> tuple[OpeningInfo, ...]:
    rooms = proj_in["rooms"]
    roles = proj_in["roles"]
    level = float(proj_in["level"])
    floors = int(proj_in["floors"])
    items: list[OpeningInfo] = []
    for wall, wall_openings in enumerate(proj_in["fixed"]):
        role = roles[wall]
        for op in wall_openings:
            floor = _opening_floor(op, level, floors)
            u = float(op["u"])
            width = float(op["width"])
            room = _match_room(rooms, wall, floor, (u - width * 0.5, u + width * 0.5, room_eps))
            items.append(
                OpeningInfo(
                    wall=wall,
                    floor=floor,
                    u=u,
                    width=width,
                    height=max(0.0, float(op["t"]) - float(op["b"])),
                    kind=op["kind"],
                    role=role,
                    room_use=room["use"],
                    room_from=float(room["from"]),
                    room_to=float(room["to"]),
                )
            )
    return tuple(items)


def _living_min_lux(proj_in: dict, selected: dict) -> float:
    lux_map = selected["lux"]
    living_ids = {r["id"] for r in proj_in["rooms"] if r["use"] == LIVING_USE}
    vals = [
        float(lux_map[rid])
        for rid in living_ids
        if rid in lux_map and lux_map[rid] is not None and math.isfinite(float(lux_map[rid]))
    ]
    if not vals:
        raise ValueError("Missing valid living room lux in audit.selected")
    return min(vals)


def _quality_ratios(selected: dict) -> tuple[float, ...]:
    quality = selected["quality"]
    ratios = []
    for key in ("corner", "pier", "aspect", "aligned", "rhythm"):
        passed, total = quality[key]
        ratios.append(float(passed) / float(total) if total > 0 else 1.0)
    return tuple(ratios)


def _living_floor_area(proj_in: dict) -> float:
    areas: dict[str, float] = {}
    for room in proj_in["rooms"]:
        if room["use"] == LIVING_USE:
            areas[room["id"]] = float(room["floorArea"])
    return sum(areas.values())


def _street_bedroom_rays_share(proj_in: dict, selected: dict) -> float:
    total_rays = float(selected["privateRays"])
    if total_rays <= 0.0:
        return 0.0
    roles = proj_in["roles"]
    street_bedrooms = {
        r["id"]
        for r in proj_in["rooms"]
        if r["use"] == BEDROOM_USE and roles[r["wall"]] == STREET_ROLE
    }
    rays_map = selected["rays"]
    street_rays = sum(float(rays_map[rid]) for rid in street_bedrooms if rid in rays_map)
    return min(1.0, street_rays / total_rays)


def _is_standard_window(op: OpeningInfo) -> bool:
    return op.kind == WINDOW_KIND and op.room_use not in FIXED_USES


def _street_std_mixed_axis_frac(openings: tuple[OpeningInfo, ...], span_eps: float) -> float:
    street_std = [op for op in openings if op.role == STREET_ROLE and _is_standard_window(op)]
    if not street_std:
        return 0.0
    mixed = 0
    for op in street_std:
        has_fixed_peer = any(
            peer.wall == op.wall
            and peer.floor != op.floor
            and abs(peer.u - op.u) <= span_eps
            and not _is_standard_window(peer)
            for peer in openings
        )
        if has_fixed_peer:
            mixed += 1
    return float(mixed) / float(len(street_std))


def _simple_base_features(
    proj_in: dict,
    selected: dict,
    outline: str,
    cfg: dict,
) -> tuple[float, ...]:
    if outline not in OUTLINE_KINDS:
        raise ValueError(f"Unknown card outline: {outline}")
    roles = proj_in["roles"]
    street_frac = sum(1 for r in roles if r == STREET_ROLE) / max(1, len(roles))
    front_rad = math.radians(float(proj_in["plot"]["front"]))
    axes_val = selected["axes"]
    mirror_val = selected["quality"]["mirror"]
    private_rays = float(selected["privateRays"])
    outline_flags = tuple(1.0 if outline == kind else 0.0 for kind in OUTLINE_KINDS)
    return (
        float(proj_in["floors"]),
        float(proj_in["width"]) / float(cfg["wall_scale"]),
        float(proj_in["depth"]) / float(cfg["wall_scale"]),
        float(len(roles)) / float(cfg["wall_count_scale"]),
        *outline_flags,
        street_frac,
        float(len(proj_in["neighbours"])),
        math.sin(front_rad),
        math.cos(front_rad),
        _living_min_lux(proj_in, selected) / float(cfg["lux_scale"]),
        float(selected["light"]) / float(cfg["lux_scale"]),
        private_rays / float(cfg["rays_scale"]),
        1.0 if private_rays > 0.0 else 0.0,
        float(selected["windows"]) / float(cfg["window_count_scale"]),
        float(axes_val) if axes_val is not None else 1.0,
        1.0 if axes_val is not None else 0.0,
        float(selected["quality"]["failRate"]),
        float(mirror_val) if mirror_val is not None else 0.0,
        1.0 if mirror_val is not None else 0.0,
        float(selected["outlets"]),
    )


def load_house_context(house_dir: Path, cfg: dict) -> HouseContext:
    project = json.loads((house_dir / "project.json").read_text(encoding="utf-8"))
    plan = json.loads((house_dir / "plan.json").read_text(encoding="utf-8"))
    audit = json.loads((house_dir / "audit.json").read_text(encoding="utf-8"))
    card = json.loads((house_dir / "card.json").read_text(encoding="utf-8"))
    proj_in = project["input"]
    selected = audit["selected"]
    wall_lengths = _wall_lengths(plan)
    openings = _extract_openings(proj_in, float(cfg["room_eps"]))
    return HouseContext(
        simple_base=_simple_base_features(proj_in, selected, card["outline"], cfg),
        wall_lengths=wall_lengths,
        openings=openings,
        quality_ratios=_quality_ratios(selected),
        living_floor_area=_living_floor_area(proj_in),
        street_bedroom_rays_share=_street_bedroom_rays_share(proj_in, selected),
        street_std_mixed_axis_frac=_street_std_mixed_axis_frac(openings, float(cfg["span_eps"])),
    )


def _action_deltas(action: dict, cfg: dict) -> tuple[float, float, float]:
    scale = float(cfg["cm_to_m"])
    return (
        float(action["living"]) * scale,
        float(action["standard"]) * scale,
        float(action["shift"]) * scale,
    )


def _transformed_openings(
    openings: tuple[OpeningInfo, ...],
    deltas: tuple[float, float, float],
) -> list[tuple[OpeningInfo, float, float]]:
    d_living, d_std, d_shift = deltas
    result = []
    for op in openings:
        u = op.u
        width = op.width
        if op.kind == WINDOW_KIND and op.room_use == LIVING_USE:
            width = op.width + d_living
        elif _is_standard_window(op):
            width = op.width + d_std
            if op.role == STREET_ROLE:
                u = op.u + d_shift
        result.append((op, u, width))
    return result


def _group_room_margins(
    transformed: list[tuple[OpeningInfo, float, float]],
    is_living: bool,
    min_corner: float,
) -> tuple[float, float, int]:
    margins = []
    for op, u, width in transformed:
        matched = (
            (op.kind == WINDOW_KIND and op.room_use == LIVING_USE)
            if is_living
            else _is_standard_window(op)
        )
        if not matched:
            continue
        left = (u - width * 0.5) - op.room_from
        right = op.room_to - (u + width * 0.5)
        margins.append(min(left, right))
    if not margins:
        return (min_corner, 0.0, 0)
    tight = sum(1 for m in margins if m < min_corner) / float(len(margins))
    return (min(margins), tight, len(margins))


def _wall_corner_stats(
    transformed: list[tuple[OpeningInfo, float, float]],
    wall_lengths: tuple[float, ...],
    min_corner: float,
) -> tuple[float, float, float]:
    base_m = []
    after_m = []
    for op, u, width in transformed:
        wlen = wall_lengths[op.wall]
        base_m.append(min(op.u - op.width * 0.5, wlen - (op.u + op.width * 0.5)))
        after_m.append(min(u - width * 0.5, wlen - (u + width * 0.5)))
    if not after_m:
        return (min_corner, min_corner, 0.0)
    b_min = min(base_m)
    a_min = min(after_m)
    return (a_min, b_min, a_min - b_min)


def _pier_stats(
    transformed: list[tuple[OpeningInfo, float, float]],
    min_pier: float,
    span_eps: float,
) -> tuple[float, float, float]:
    groups: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for op, u, width in transformed:
        groups.setdefault((op.wall, op.floor), []).append((u, width))
    piers = []
    for items in groups.values():
        ordered = sorted(items, key=lambda pair: pair[0])
        for idx in range(len(ordered) - 1):
            u1, w1 = ordered[idx]
            u2, w2 = ordered[idx + 1]
            piers.append((u2 - w2 * 0.5) - (u1 + w1 * 0.5))
    if not piers:
        return (min_pier, 0.0, 0.0)
    tight = sum(1 for gap in piers if gap < min_pier) / float(len(piers))
    overlap = sum(1 for gap in piers if gap < span_eps) / float(len(piers))
    return (min(piers), tight, overlap)


def _glazing_deltas(
    ctx: HouseContext,
    deltas: tuple[float, float, float],
    cfg: dict,
) -> tuple[float, ...]:
    d_living, d_std, _ = deltas
    liv_ops = [op for op in ctx.openings if op.kind == WINDOW_KIND and op.room_use == LIVING_USE]
    std_ops = [op for op in ctx.openings if _is_standard_window(op)]
    liv_rel = d_living / (sum(o.width for o in liv_ops) / len(liv_ops)) if liv_ops else 0.0
    std_rel = d_std / (sum(o.width for o in std_ops) / len(std_ops)) if std_ops else 0.0
    liv_area = sum(o.width * o.height for o in liv_ops)
    liv_ratio = liv_area / ctx.living_floor_area if ctx.living_floor_area > 0 else 0.0
    liv_delta = sum(d_living * o.height for o in liv_ops) / max(1e-6, liv_area)
    st_bed = [op for op in std_ops if op.role == STREET_ROLE and op.room_use == BEDROOM_USE]
    st_bed_area = sum(o.width * o.height for o in st_bed)
    st_bed_delta = sum(d_std * o.height for o in st_bed) / max(1e-6, st_bed_area) if st_bed else 0.0
    return (
        liv_rel,
        std_rel,
        liv_ratio,
        liv_delta,
        st_bed_delta,
        float(len(st_bed)) / float(cfg["window_count_scale"]),
    )


def _width_bounds_margins(
    transformed: list[tuple[OpeningInfo, float, float]],
    cfg: dict,
) -> tuple[float, float]:
    min_lim = float(cfg["min_window_m"])
    max_lim = float(cfg["max_window_m"])
    widths = [
        w
        for op, _, w in transformed
        if (op.kind == WINDOW_KIND and op.room_use == LIVING_USE) or _is_standard_window(op)
    ]
    return (
        min((w - min_lim for w in widths), default=0.0),
        min((max_lim - w for w in widths), default=0.0),
    )


def _margin_tail(
    ctx: HouseContext,
    deltas: tuple[float, float, float],
    cfg: dict,
) -> tuple[float, ...]:
    transformed = _transformed_openings(ctx.openings, deltas)
    min_corner = float(cfg["min_corner_m"])
    liv_min, liv_tight, liv_cnt = _group_room_margins(transformed, True, min_corner)
    std_min, std_tight, std_cnt = _group_room_margins(transformed, False, min_corner)
    c_after, c_base, c_delta = _wall_corner_stats(transformed, ctx.wall_lengths, min_corner)
    p_min, p_tight, p_overlap = _pier_stats(
        transformed, float(cfg["min_pier_m"]), float(cfg["span_eps"])
    )
    st_std_cnt = sum(1 for o in ctx.openings if o.role == STREET_ROLE and _is_standard_window(o))
    shift_axis_risk = (1.0 if deltas[2] != 0.0 else 0.0) * ctx.street_std_mixed_axis_frac
    w_scale = float(cfg["window_count_scale"])
    return (
        float(liv_cnt) / w_scale,
        float(std_cnt) / w_scale,
        float(st_std_cnt) / w_scale,
        liv_min,
        liv_tight,
        std_min,
        std_tight,
        c_after,
        c_base,
        c_delta,
        p_min,
        p_tight,
        p_overlap,
        *_width_bounds_margins(transformed, cfg),
        *_glazing_deltas(ctx, deltas, cfg),
        *ctx.quality_ratios,
        ctx.street_bedroom_rays_share,
        ctx.street_std_mixed_axis_frac,
        shift_axis_risk,
    )


def extract_features(
    ctx: HouseContext,
    action: dict,
    feature_set: FeatureSet,
    cfg: dict,
) -> tuple[float, ...]:
    deltas = _action_deltas(action, cfg)
    d_living, d_std, d_shift = deltas
    simple = (d_living, d_std, d_shift, abs(d_shift), *ctx.simple_base)
    if feature_set is FeatureSet.SIMPLE:
        return _ensure_finite(simple)
    return _ensure_finite((*simple, *_margin_tail(ctx, deltas, cfg)))


def _ensure_finite(values: tuple[float, ...]) -> tuple[float, ...]:
    for val in values:
        if not math.isfinite(val):
            raise ValueError(f"Non-finite feature value: {val}")
    return values

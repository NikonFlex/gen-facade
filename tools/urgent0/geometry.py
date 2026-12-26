"""Точная рациональная 2D-геометрия, квадратура неба и обратный индекс порогов."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction
from itertools import pairwise

from tools.urgent0.schema import (
    DiskSpec,
    EvalMode,
    NeighborInterval,
    PointMM,
    PolygonMM,
    RaySpec,
    RefusalCode,
    SiteMeta,
    UrgentRefusal,
    UrgentScene,
    require_int,
)

PI_50 = Decimal("3.14159265358979323846264338327950288419716939937510")


def _ceil_fraction(value: Fraction) -> int:
    return -(-value.numerator // value.denominator)


def _validate_bound_pair(pair: tuple[int, int], name: str) -> tuple[int, int]:
    lo = require_int(pair[0], f"{name}.lo")
    hi = require_int(pair[1], f"{name}.hi")
    if lo < 0 or lo > hi:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"invalid bounds for {name}")
    return lo, hi


def _on_segment(px: Fraction, py: Fraction, a: PointMM, b: PointMM) -> bool:
    cross = (b.x_mm - a.x_mm) * (py - a.y_mm) - (b.y_mm - a.y_mm) * (px - a.x_mm)
    if cross != 0:
        return False
    in_x = min(a.x_mm, b.x_mm) <= px <= max(a.x_mm, b.x_mm)
    in_y = min(a.y_mm, b.y_mm) <= py <= max(a.y_mm, b.y_mm)
    return in_x and in_y


def _ring_relation(px: Fraction, py: Fraction, ring: tuple[PointMM, ...]) -> tuple[bool, bool]:
    inside = False
    for a, b in pairwise(ring):
        if _on_segment(px, py, a, b):
            return True, False
        if (a.y_mm > py) != (b.y_mm > py):
            x_int = a.x_mm + (py - a.y_mm) * (b.x_mm - a.x_mm) / (b.y_mm - a.y_mm)
            if px < x_int:
                inside = not inside
    return False, inside


def point_in_polygon_exact(px: Fraction, py: Fraction, polygon: PolygonMM) -> bool:
    """Точная принадлежность точки замкнутому полигону с отверстиями."""
    on_outer, in_outer = _ring_relation(px, py, polygon.outer)
    if on_outer:
        return True
    if not in_outer:
        return False
    for hole in polygon.holes:
        on_hole, in_hole = _ring_relation(px, py, hole)
        if on_hole:
            return True
        if in_hole:
            return False
    return True


def _edge_params(
    origin: tuple[Fraction, Fraction],
    vec: tuple[Fraction, Fraction],
    segment: tuple[PointMM, PointMM],
) -> list[Fraction]:
    ox, oy = origin
    vx, vy = vec
    a, b = segment
    dx, dy = Fraction(b.x_mm - a.x_mm), Fraction(b.y_mm - a.y_mm)
    denom = vx * dy - vy * dx
    if denom != 0:
        t_val = ((a.x_mm - ox) * dy - (a.y_mm - oy) * dx) / denom
        u_val = ((a.x_mm - ox) * vy - (a.y_mm - oy) * vx) / denom
        return [t_val] if t_val >= 0 and 0 <= u_val <= 1 else []
    if (a.x_mm - ox) * vy != (a.y_mm - oy) * vx:
        return []
    step, start, coords = (vx, ox, (a.x_mm, b.x_mm)) if vx != 0 else (vy, oy, (a.y_mm, b.y_mm))
    return [t for t in ((c - start) / step for c in coords) if t >= 0]


def merged_ray_segments(
    origin: tuple[Fraction, Fraction],
    vec: tuple[Fraction, Fraction],
    polygon: PolygonMM,
) -> list[tuple[Fraction, Fraction]]:
    """Находит максимальные замкнутые отрезки [a, b] пересечения луча с полигоном."""
    ox, oy = origin
    vx, vy = vec
    events: set[Fraction] = {Fraction(0)}
    for ring in (polygon.outer, *polygon.holes):
        for seg in pairwise(ring):
            events.update(_edge_params(origin, vec, seg))
    ordered = sorted(events)
    raw = [
        (t0, t1)
        for t0, t1 in pairwise(ordered)
        if point_in_polygon_exact(ox + (t0 + t1) * vx / 2, oy + (t0 + t1) * vy / 2, polygon)
    ]
    raw.extend(
        (pt, pt) for pt in ordered if point_in_polygon_exact(ox + pt * vx, oy + pt * vy, polygon)
    )
    return _merge_closed(sorted(raw))


def _merge_closed(segs: list[tuple[Fraction, Fraction]]) -> list[tuple[Fraction, Fraction]]:
    merged: list[tuple[Fraction, Fraction]] = []
    for start, end in segs:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


@dataclass(frozen=True)
class _DiskQuery:
    origin: tuple[Fraction, Fraction]
    vec: tuple[Fraction, Fraction]
    center: tuple[Fraction, Fraction]
    radius_sq: Fraction

    def outside(self, t_val: Fraction) -> bool:
        dx = self.origin[0] + t_val * self.vec[0] - self.center[0]
        dy = self.origin[1] + t_val * self.vec[1] - self.center[1]
        return dx * dx + dy * dy > self.radius_sq


def _segment_threshold(
    seg: tuple[Fraction, Fraction],
    ray: RaySpec,
    base_mm: int,
    disk: _DiskQuery,
) -> int | None:
    a, b = seg
    if disk.outside(a):
        return None
    vz = ray.direction_mm[2]
    z_a = ray.origin_z_mm + a * vz
    if z_a >= base_mm:
        return _ceil_fraction(z_a - base_mm)
    if vz == 0:
        return None
    t_g = Fraction(base_mm - ray.origin_z_mm, vz)
    if t_g <= b and not disk.outside(t_g):
        return 0
    return None


def ray_polygon_threshold_mm(
    ray: RaySpec,
    polygon: PolygonMM,
    base_mm: int,
    disk: DiskSpec,
) -> int | None:
    """Точный минимальный порог высоты h (мм), при котором полигон блокирует луч."""
    ox, oy = Fraction(ray.origin_half_mm[0], 2), Fraction(ray.origin_half_mm[1], 2)
    vx, vy, _ = ray.direction_mm
    ax, ay = Fraction(disk.anchor_half_mm[0], 2), Fraction(disk.anchor_half_mm[1], 2)
    dq = _DiskQuery((ox, oy), (Fraction(vx), Fraction(vy)), (ax, ay), Fraction(disk.radius_mm**2))
    if dq.outside(Fraction(0)):
        raise UrgentRefusal(RefusalCode.GEOMETRY_INVALID, "ray origin outside disk")
    if vx == 0 and vy == 0:
        if not point_in_polygon_exact(ox, oy, polygon):
            return None
        return _ceil_fraction(max(Fraction(0), Fraction(ray.origin_z_mm - base_mm)))
    segs = merged_ray_segments((ox, oy), (Fraction(vx), Fraction(vy)), polygon)
    hits = [val for seg in segs if (val := _segment_threshold(seg, ray, base_mm, dq)) is not None]
    return min(hits) if hits else None


def ray_neighbor_threshold_mm(
    ray: RaySpec,
    neighbor: NeighborInterval,
    site: SiteMeta,
) -> int | None:
    """Минимальный порог высоты по всем фрагментам соседа."""
    disk = DiskSpec(site.anchor_half_mm, site.radius_mm)
    hits = [
        val
        for poly in neighbor.polygons
        if (val := ray_polygon_threshold_mm(ray, poly, neighbor.base_mm, disk)) is not None
    ]
    return min(hits) if hits else None


def quadrature_weight_ulx(area_mm2: int, dist_mm: int, dz_mm: int, length_mm: int) -> int:
    """Вес ячейки квадратуры неба в микролюксах с точностью Decimal(50)."""
    if area_mm2 <= 0 or dist_mm <= 0 or dz_mm <= 0 or length_mm <= 0:
        return 0
    with localcontext() as ctx:
        ctx.prec = 50
        ctx.rounding = ROUND_HALF_EVEN
        num = Decimal(10**6) * (Decimal(10_000) / PI_50) * Decimal("0.7")
        geom = Decimal(area_mm2) * Decimal(dist_mm) * Decimal(dz_mm)
        den = Decimal(length_mm) ** 4
        return int((num * geom / den).to_integral_value(rounding=ROUND_HALF_EVEN))


@dataclass(frozen=True)
class RayIndex:
    scene: UrgentScene
    scene_hash: str
    pool_hash: str
    ray_map: dict[str, RaySpec]
    postings: dict[str, tuple[tuple[int, str], ...]]
    room_keys: tuple[tuple[str, str], ...]
    room_rays: dict[tuple[str, str], tuple[str, ...]]
    ray_neighbors: dict[str, tuple[tuple[str, int], ...]]


@dataclass(frozen=True)
class IndexState:
    scene_hash: str
    bounds: tuple[tuple[str, int, int], ...]
    blocker_lo: tuple[tuple[str, int], ...]
    blocker_hi: tuple[tuple[str, int], ...]
    room_light_lo: tuple[tuple[str, str, int], ...]
    room_light_hi: tuple[tuple[str, str, int], ...]


def build_index(scene: UrgentScene) -> RayIndex:
    """Строит неизменяемый обратный индекс критических порогов сцены."""
    ray_map = {ray.ray_id: ray for ray in sorted(scene.rays, key=lambda r: r.ray_id)}
    postings_raw: dict[str, list[tuple[int, str]]] = {n.neighbor_id: [] for n in scene.neighbors}
    ray_nbr_raw: dict[str, list[tuple[str, int]]] = {rid: [] for rid in ray_map}
    for nbr in sorted(scene.neighbors, key=lambda item: item.neighbor_id):
        for rid, ray in ray_map.items():
            thresh = ray_neighbor_threshold_mm(ray, nbr, scene.site)
            if thresh is not None:
                postings_raw[nbr.neighbor_id].append((thresh, rid))
                ray_nbr_raw[rid].append((nbr.neighbor_id, thresh))
    room_rays_raw: dict[tuple[str, str], list[str]] = {
        (c.candidate_id, r_id): []
        for c in sorted(scene.candidates, key=lambda item: item.candidate_id)
        for r_id, _ in sorted(c.room_thresholds_ulx)
    }
    for rid, ray in ray_map.items():
        room_rays_raw[(ray.candidate_id, ray.room_id)].append(rid)
    return RayIndex(
        scene=scene,
        scene_hash=scene.scene_hash(),
        pool_hash=scene.pool_hash(),
        ray_map=ray_map,
        postings={nid: tuple(sorted(items)) for nid, items in postings_raw.items()},
        room_keys=tuple(sorted(room_rays_raw)),
        room_rays={key: tuple(rids) for key, rids in room_rays_raw.items()},
        ray_neighbors={rid: tuple(items) for rid, items in ray_nbr_raw.items()},
    )


def _room_lights(index: RayIndex, blockers: dict[str, int]) -> tuple[tuple[str, str, int], ...]:
    return tuple(
        (
            cid,
            rid,
            sum(
                index.ray_map[ray_id].weight_ulx
                for ray_id in index.room_rays[(cid, rid)]
                if blockers[ray_id] == 0
            ),
        )
        for cid, rid in index.room_keys
    )


def lights_map(items: tuple[tuple[str, str, int], ...]) -> dict[tuple[str, str], int]:
    """Преобразует кортеж освещённости комнат в словарь."""
    return {(cid, rid): val for cid, rid, val in items}


def _pack_state(
    index: RayIndex,
    bounds: dict[str, tuple[int, int]],
    blockers: tuple[dict[str, int], dict[str, int]],
    lights: tuple[dict[tuple[str, str], int], dict[tuple[str, str], int]],
) -> IndexState:
    blk_lo, blk_hi = blockers
    lit_lo, lit_hi = lights
    return IndexState(
        scene_hash=index.scene_hash,
        bounds=tuple((nid, lo, hi) for nid, (lo, hi) in sorted(bounds.items())),
        blocker_lo=tuple(sorted(blk_lo.items())),
        blocker_hi=tuple(sorted(blk_hi.items())),
        room_light_lo=tuple((c, r, lit_lo[(c, r)]) for c, r in index.room_keys),
        room_light_hi=tuple((c, r, lit_hi[(c, r)]) for c, r in index.room_keys),
    )


def full_scan_state(
    index: RayIndex,
    bounds_map: dict[str, tuple[int, int]] | None = None,
) -> IndexState:
    """Эталонный полный проход по всем лучам и соседям."""
    defaults = {n.neighbor_id: (n.lo_mm, n.hi_mm) for n in index.scene.neighbors}
    resolved = {
        nid: _validate_bound_pair(bounds_map[nid], nid)
        if bounds_map and nid in bounds_map
        else defaults[nid]
        for nid in sorted(defaults)
    }
    blk_lo = {
        rid: sum(1 for nid, k in index.ray_neighbors[rid] if resolved[nid][0] >= k)
        for rid in sorted(index.ray_map)
    }
    blk_hi = {
        rid: sum(1 for nid, k in index.ray_neighbors[rid] if resolved[nid][1] >= k)
        for rid in sorted(index.ray_map)
    }
    lit_lo = lights_map(_room_lights(index, blk_lo))
    lit_hi = lights_map(_room_lights(index, blk_hi))
    return _pack_state(index, resolved, (blk_lo, blk_hi), (lit_lo, lit_hi))


def init_state(
    index: RayIndex,
    bounds_map: dict[str, tuple[int, int]] | None = None,
) -> IndexState:
    """Инициализирует состояние коробки для заданного индекса."""
    return full_scan_state(index, bounds_map)


def _apply_delta(
    index: RayIndex,
    blockers: dict[str, int],
    lights: dict[tuple[str, str], int],
    delta_spec: tuple[str, int, int],
) -> None:
    nid, old_h, new_h = delta_spec
    if old_h == new_h:
        return
    lo_h, hi_h = (old_h, new_h) if old_h < new_h else (new_h, old_h)
    sign = 1 if new_h > old_h else -1
    for thresh, rid in index.postings[nid]:
        if thresh <= lo_h or thresh > hi_h:
            continue
        prev = blockers[rid]
        curr = prev + sign
        blockers[rid] = curr
        ray = index.ray_map[rid]
        key = (ray.candidate_id, ray.room_id)
        if prev == 0 and curr == 1:
            lights[key] -= ray.weight_ulx
        elif prev == 1 and curr == 0:
            lights[key] += ray.weight_ulx


def update_neighbor_bound(
    index: RayIndex,
    state: IndexState,
    neighbor_id: str,
    new_bounds: tuple[int, int],
) -> IndexState:
    """Инкрементально обновляет границы одного соседа со сверкой scene_hash."""
    if state.scene_hash != index.scene_hash:
        raise UrgentRefusal(RefusalCode.INDEX_STALE, "index hash mismatch")
    new_lo, new_hi = _validate_bound_pair(new_bounds, neighbor_id)
    bounds = {nid: (lo, hi) for nid, lo, hi in state.bounds}
    old_lo, old_hi = bounds[neighbor_id]
    bounds[neighbor_id] = (new_lo, new_hi)
    blk_lo, blk_hi = dict(state.blocker_lo), dict(state.blocker_hi)
    lit_lo, lit_hi = lights_map(state.room_light_lo), lights_map(state.room_light_hi)
    _apply_delta(index, blk_lo, lit_lo, (neighbor_id, old_lo, new_lo))
    _apply_delta(index, blk_hi, lit_hi, (neighbor_id, old_hi, new_hi))
    return _pack_state(index, bounds, (blk_lo, blk_hi), (lit_lo, lit_hi))


def direct_light_ulx(
    scene: UrgentScene,
    heights_mm: dict[str, int],
    candidate_id: str,
    room_id: str,
) -> int:
    """Прямой расчёт освещённости комнаты по полным высотам."""
    nbrs = {nbr.neighbor_id: nbr for nbr in scene.neighbors}
    total = 0
    for ray in scene.rays:
        if ray.candidate_id != candidate_id or ray.room_id != room_id:
            continue
        if not any(
            (thresh := ray_neighbor_threshold_mm(ray, nbr, scene.site)) is not None
            and heights_mm.get(nid, 0) >= thresh
            for nid, nbr in nbrs.items()
        ):
            total += ray.weight_ulx
    return total


def direct_feasible(scene: UrgentScene, heights_mm: dict[str, int], mode: EvalMode) -> bool:
    """Проверка допустимости на заданных высотах."""
    flags = [
        cand.fixed_ok
        and all(
            direct_light_ulx(scene, heights_mm, cand.candidate_id, rid) >= thr
            for rid, thr in cand.room_thresholds_ulx
        )
        for cand in scene.candidates
    ]
    return any(flags) if mode is EvalMode.FEASIBILITY_POOL else all(flags)

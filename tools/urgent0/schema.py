"""Замкнутые типы, перечисления, валидаторы и канонические хеши URGENT-0."""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from pathlib import Path
from typing import Any

INT64_MAX = (1 << 63) - 1
PROTOCOL_PATH = Path(__file__).resolve().with_name("protocol.toml")


class RunPhase(StrEnum):
    INIT = "init"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"


class EvalMode(StrEnum):
    CERTIFY_CANDIDATES = "certify_candidates"
    FEASIBILITY_POOL = "feasibility_pool"


class CertStatus(StrEnum):
    CERTIFIED_VALID = "certified_valid"
    CERTIFIED_INVALID = "certified_invalid"
    UNDECIDED_NEEDS_QUERY = "undecided_needs_query"


class CertScope(StrEnum):
    FIXED_CANDIDATE = "fixed_candidate"
    FIXED_POOL = "fixed_pool"


class PolicyKind(StrEnum):
    ACTIVE_HEIGHT_QUERY = "active_height_query"
    RANDOM = "random"
    NEAREST_NEIGHBOR = "nearest_neighbor"
    MAX_HEIGHT_UNCERTAINTY = "max_height_uncertainty"
    MAX_SHADOW_AREA = "max_shadow_area"
    FULL_ORACLE_QUERY = "full_oracle_query"


class AuditVerdict(StrEnum):
    GO = "GO"
    NO_GO = "NO_GO"
    EXPLORATORY_ONLY = "EXPLORATORY_ONLY"


class CityId(StrEnum):
    DELFT = "delft"
    AMSTERDAM = "amsterdam"
    ROTTERDAM = "rotterdam"


CITY_ORDER = (CityId.DELFT, CityId.AMSTERDAM, CityId.ROTTERDAM)


class RefusalCode(StrEnum):
    ACCESS_DENIED = "urgent0_access_denied"
    RATE_LIMITED = "urgent0_rate_limited"
    TIMEOUT = "urgent0_timeout"
    HOST_UNREACHABLE = "urgent0_host_unreachable"
    SCHEMA_INVALID = "urgent0_schema_invalid"
    PAGINATION_INCOMPLETE = "urgent0_pagination_incomplete"
    ID_CONFLICT = "urgent0_id_conflict"
    MISSING_FILE = "urgent0_missing_file"
    DIGEST_MISMATCH = "urgent0_digest_mismatch"
    TRUTH_INCOMPLETE = "urgent0_truth_incomplete"
    PRIOR_MISS = "urgent0_prior_miss"
    INT64_OVERFLOW = "urgent0_int64_overflow"
    INDEX_STALE = "urgent0_index_stale"
    MONOTONICITY_BROKEN = "urgent0_monotonicity_broken"
    GEOMETRY_INVALID = "urgent0_geometry_invalid"
    OFFLINE_MISS = "urgent0_offline_miss"
    PHASE_INVALID = "urgent0_phase_invalid"


class UrgentRefusal(Exception):
    """Типизированный отказ протокола URGENT-0 с кодом причины."""

    def __init__(self, code: RefusalCode, detail: str = "") -> None:
        super().__init__(f"{code.value}: {detail}" if detail else code.value)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class GeometryConfig:
    radius_mm: int


@dataclass(frozen=True)
class LightConfig:
    threshold_ulx: int


@dataclass(frozen=True)
class GateConfig:
    min_unique_coverage_num: int
    min_unique_coverage_den: int
    min_dtm_coverage_num: int
    min_dtm_coverage_den: int
    min_complete_hosts_per_city: int
    min_complete_tiles_per_city: int
    min_overlap_scenes_per_city: int
    min_undecided_hosts_per_city: int


@dataclass(frozen=True)
class NetworkConfig:
    page_deadline_s: float
    max_response_bytes: int
    allowed_hosts: tuple[str, ...]
    bag3d_url: str


@dataclass(frozen=True)
class ProtocolConfig:
    protocol_version: str
    cutoff_utc: str
    geometry: GeometryConfig
    light: LightConfig
    gates: GateConfig
    network: NetworkConfig


def load_protocol(path: Path = PROTOCOL_PATH) -> ProtocolConfig:
    """Читает параметры протокола из TOML в типизированную структуру."""
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    g, net = raw["gates"], raw["network"]
    return ProtocolConfig(
        protocol_version=str(raw["protocol_version"]),
        cutoff_utc=str(raw["cutoff_utc"]),
        geometry=GeometryConfig(int(raw["geometry"]["radius_mm"])),
        light=LightConfig(int(raw["light"]["threshold_ulx"])),
        gates=GateConfig(
            int(g["min_unique_coverage_num"]),
            int(g["min_unique_coverage_den"]),
            int(g["min_dtm_coverage_num"]),
            int(g["min_dtm_coverage_den"]),
            int(g["min_complete_hosts_per_city"]),
            int(g["min_complete_tiles_per_city"]),
            int(g["min_overlap_scenes_per_city"]),
            int(g["min_undecided_hosts_per_city"]),
        ),
        network=NetworkConfig(
            float(net["page_deadline_s"]),
            int(net["max_response_bytes"]),
            tuple(str(h) for h in net["allowed_hosts"]),
            str(net["bag3d_url"]),
        ),
    )


def require_int(value: Any, name: str) -> int:
    """Проверяет, что значение — целое число, не bool."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"{name} must be int")
    return value


def require_bool(value: Any, name: str) -> bool:
    """Проверяет, что значение — строго bool."""
    if not isinstance(value, bool):
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"{name} must be bool")
    return value


def _require_nonneg_int64(value: Any, name: str) -> int:
    num = require_int(value, name)
    if num < 0 or num > INT64_MAX:
        code = RefusalCode.INT64_OVERFLOW if num > INT64_MAX else RefusalCode.SCHEMA_INVALID
        raise UrgentRefusal(code, f"{name} out of range")
    return num


def _require_int_pair(pair: Any, name: str) -> tuple[int, int]:
    if not isinstance(pair, tuple) or len(pair) != 2:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"{name} must be 2-tuple")
    return require_int(pair[0], f"{name}[0]"), require_int(pair[1], f"{name}[1]")


def _canonical_digest(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class DiskSpec:
    anchor_half_mm: tuple[int, int]
    radius_mm: int

    def __post_init__(self) -> None:
        _require_int_pair(self.anchor_half_mm, "anchor_half_mm")
        if require_int(self.radius_mm, "radius_mm") <= 0:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "radius_mm must be positive")


@dataclass(frozen=True)
class TrialSpec:
    mode: EvalMode
    policy: PolicyKind
    budget: int
    seed: int | None = None

    def __post_init__(self) -> None:
        if require_int(self.budget, "budget") < 0:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "budget must be >= 0")


@dataclass(frozen=True)
class PointMM:
    x_mm: int
    y_mm: int

    def __post_init__(self) -> None:
        require_int(self.x_mm, "x_mm")
        require_int(self.y_mm, "y_mm")


def _orient_xy(a: tuple[int, int], b: tuple[int, int], c: tuple[int, int]) -> int:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_seg(p: tuple[int, int], q: tuple[int, int], r: tuple[int, int]) -> bool:
    return min(p[0], r[0]) <= q[0] <= max(p[0], r[0]) and (
        min(p[1], r[1]) <= q[1] <= max(p[1], r[1])
    )


def segments_intersect(
    s1: tuple[tuple[int, int], tuple[int, int]],
    s2: tuple[tuple[int, int], tuple[int, int]],
) -> bool:
    """Точная проверка пересечения двух замкнутых целочисленных отрезков."""
    a, b = s1
    c, d = s2
    o1, o2 = _orient_xy(a, b, c), _orient_xy(a, b, d)
    o3, o4 = _orient_xy(c, d, a), _orient_xy(c, d, b)
    if (o1 * o2 < 0) and (o3 * o4 < 0):
        return True
    return any(
        o == 0 and _on_seg(p, q, r)
        for o, p, q, r in ((o1, a, c, b), (o2, a, d, b), (o3, c, a, d), (o4, c, b, d))
    )


def _validate_ring(ring: tuple[PointMM, ...], name: str) -> None:
    if len(ring) < 4 or ring[0] != ring[-1]:
        raise UrgentRefusal(RefusalCode.GEOMETRY_INVALID, f"{name} must be closed ring")
    area2 = sum(a.x_mm * b.y_mm - b.x_mm * a.y_mm for a, b in pairwise(ring))
    if area2 == 0:
        raise UrgentRefusal(RefusalCode.GEOMETRY_INVALID, f"{name} has zero area")
    edges = [((a.x_mm, a.y_mm), (b.x_mm, b.y_mm)) for a, b in pairwise(ring)]
    count = len(edges)
    for i in range(count):
        for j in range(i + 2, count):
            if i == 0 and j == count - 1:
                continue
            if segments_intersect(edges[i], edges[j]):
                raise UrgentRefusal(RefusalCode.GEOMETRY_INVALID, f"{name} self-intersects")


@dataclass(frozen=True)
class PolygonMM:
    outer: tuple[PointMM, ...]
    holes: tuple[tuple[PointMM, ...], ...] = ()

    def __post_init__(self) -> None:
        _validate_ring(self.outer, "outer")
        for idx, hole in enumerate(self.holes):
            _validate_ring(hole, f"hole[{idx}]")


@dataclass(frozen=True)
class NeighborInterval:
    neighbor_id: str
    polygons: tuple[PolygonMM, ...]
    base_mm: int
    lo_mm: int
    hi_mm: int

    def __post_init__(self) -> None:
        require_int(self.base_mm, "base_mm")
        lo, hi = require_int(self.lo_mm, "lo_mm"), require_int(self.hi_mm, "hi_mm")
        if not self.neighbor_id or not self.polygons or lo < 0 or lo > hi:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "invalid neighbor interval")


@dataclass(frozen=True)
class RaySpec:
    ray_id: str
    candidate_id: str
    room_id: str
    origin_half_mm: tuple[int, int]
    origin_z_mm: int
    direction_mm: tuple[int, int, int]
    weight_ulx: int
    area_mm2: int = 1

    def __post_init__(self) -> None:
        _require_int_pair(self.origin_half_mm, "origin_half_mm")
        require_int(self.origin_z_mm, "origin_z_mm")
        vx, vy, vz = (require_int(val, "direction_mm") for val in self.direction_mm)
        if vz < 0 or (vx == 0 and vy == 0 and vz == 0):
            raise UrgentRefusal(RefusalCode.GEOMETRY_INVALID, "ray direction invalid")
        _require_nonneg_int64(self.weight_ulx, "weight_ulx")
        _require_nonneg_int64(self.area_mm2, "area_mm2")


@dataclass(frozen=True)
class FacadeCandidate:
    candidate_id: str
    room_thresholds_ulx: tuple[tuple[str, int], ...]
    fixed_ok: bool = True

    def __post_init__(self) -> None:
        if not self.candidate_id or not self.room_thresholds_ulx:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "empty candidate rooms")
        seen: set[str] = set()
        for room_id, thresh in self.room_thresholds_ulx:
            if room_id in seen:
                raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate room {room_id}")
            seen.add(room_id)
            _require_nonneg_int64(thresh, f"threshold[{room_id}]")


@dataclass(frozen=True)
class SiteMeta:
    crs: str
    anchor_half_mm: tuple[int, int]
    normal_mm: tuple[int, int]
    z_floor0_abs_mm: int
    radius_mm: int
    physics_version: str = "1"
    facade_segment_half_mm: tuple[tuple[int, int], tuple[int, int]] | None = None
    envelope_tag: str = "default"
    roof_tag: str = "flat"
    decor_tag: str = "base"
    dem_digest: str = ""

    def __post_init__(self) -> None:
        _require_int_pair(self.anchor_half_mm, "anchor_half_mm")
        _require_int_pair(self.normal_mm, "normal_mm")
        require_int(self.z_floor0_abs_mm, "z_floor0_abs_mm")
        if not self.crs or require_int(self.radius_mm, "radius_mm") <= 0:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "invalid site metadata")


def _ring_data(ring: tuple[PointMM, ...]) -> list[list[int]]:
    return [[pt.x_mm, pt.y_mm] for pt in ring]


def _site_payload(site: SiteMeta) -> list[Any]:
    return [
        site.crs,
        list(site.anchor_half_mm),
        list(site.normal_mm),
        site.z_floor0_abs_mm,
        site.radius_mm,
        site.physics_version,
        site.facade_segment_half_mm,
        site.envelope_tag,
        site.roof_tag,
        site.decor_tag,
        site.dem_digest,
    ]


def _neighbor_payload(nbr: NeighborInterval) -> list[Any]:
    polys = [[_ring_data(p.outer), [_ring_data(h) for h in p.holes]] for p in nbr.polygons]
    return [nbr.neighbor_id, nbr.base_mm, nbr.lo_mm, nbr.hi_mm, polys]


def _validate_candidates(candidates: tuple[FacadeCandidate, ...]) -> dict[str, set[str]]:
    if not candidates:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "empty candidate pool")
    room_map: dict[str, set[str]] = {}
    for cand in candidates:
        if cand.candidate_id in room_map:
            raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate {cand.candidate_id}")
        room_map[cand.candidate_id] = {rid for rid, _ in cand.room_thresholds_ulx}
    return room_map


def _validate_neighbors(neighbors: tuple[NeighborInterval, ...]) -> None:
    seen: set[str] = set()
    for nbr in neighbors:
        if nbr.neighbor_id in seen:
            raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate {nbr.neighbor_id}")
        seen.add(nbr.neighbor_id)


def _validate_ray_refs(
    site: SiteMeta,
    rays: tuple[RaySpec, ...],
    room_map: dict[str, set[str]],
) -> None:
    seen: set[str] = set()
    totals: dict[tuple[str, str], int] = {}
    ax, ay = site.anchor_half_mm
    lim_sq = (2 * site.radius_mm) ** 2
    for ray in rays:
        if ray.ray_id in seen:
            raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate {ray.ray_id}")
        seen.add(ray.ray_id)
        if ray.room_id not in room_map.get(ray.candidate_id, set()):
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"unknown room {ray.room_id}")
        dx, dy = ray.origin_half_mm[0] - ax, ray.origin_half_mm[1] - ay
        if dx * dx + dy * dy > lim_sq:
            raise UrgentRefusal(RefusalCode.GEOMETRY_INVALID, f"origin outside disk {ray.ray_id}")
        key = (ray.candidate_id, ray.room_id)
        totals[key] = totals.get(key, 0) + ray.weight_ulx
        if totals[key] > INT64_MAX:
            raise UrgentRefusal(RefusalCode.INT64_OVERFLOW, f"room weight overflow {key}")


@dataclass(frozen=True)
class UrgentScene:
    scene_id: str
    site: SiteMeta
    neighbors: tuple[NeighborInterval, ...]
    candidates: tuple[FacadeCandidate, ...]
    rays: tuple[RaySpec, ...]

    def __post_init__(self) -> None:
        if not self.scene_id:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "empty scene_id")
        room_map = _validate_candidates(self.candidates)
        _validate_neighbors(self.neighbors)
        _validate_ray_refs(self.site, self.rays, room_map)

    def pool_hash(self) -> str:
        """Канонический SHA-256 пула кандидатов и их лучей."""
        cands = [
            [c.candidate_id, c.fixed_ok, sorted(c.room_thresholds_ulx)]
            for c in sorted(self.candidates, key=lambda item: item.candidate_id)
        ]
        rays = [
            [
                r.ray_id,
                r.candidate_id,
                r.room_id,
                list(r.origin_half_mm),
                r.origin_z_mm,
                list(r.direction_mm),
                r.weight_ulx,
                r.area_mm2,
            ]
            for r in sorted(self.rays, key=lambda item: item.ray_id)
        ]
        return _canonical_digest({"candidates": cands, "rays": rays})

    def scene_hash(self) -> str:
        """Канонический SHA-256 полной физики, геометрии и prior."""
        ordered_n = sorted(self.neighbors, key=lambda item: item.neighbor_id)
        payload = {
            "scene_id": self.scene_id,
            "pool_hash": self.pool_hash(),
            "site": _site_payload(self.site),
            "neighbors": [_neighbor_payload(nbr) for nbr in ordered_n],
        }
        return _canonical_digest(payload)


@dataclass(frozen=True)
class PublicView:
    scene_id: str
    scene_hash: str
    pool_hash: str
    neighbors: tuple[NeighborInterval, ...]
    candidates: tuple[FacadeCandidate, ...]


@dataclass(frozen=True)
class TruthTable:
    scene_id: str
    heights_mm: tuple[tuple[str, int], ...]

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for nid, height in self.heights_mm:
            if nid in seen:
                raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate truth {nid}")
            seen.add(nid)
            require_int(height, f"height[{nid}]")


@dataclass(frozen=True)
class Certificate:
    mode: EvalMode
    scope: CertScope
    status: CertStatus
    scene_hash: str
    pool_hash: str
    state_digest: str
    candidate_statuses: tuple[tuple[str, CertStatus], ...]
    witness_id: str | None
    room_lights_lo_hi: tuple[tuple[str, str, int, int], ...]


def compute_state_digest(
    scene_hash: str,
    bounds: tuple[tuple[str, int, int], ...],
) -> str:
    """Контрольная сумма текущих границ коробки."""
    return _canonical_digest({"scene_hash": scene_hash, "bounds": sorted(bounds)})


def validate_truth(scene: UrgentScene, truth: TruthTable) -> dict[str, int]:
    """Проверяет полноту таблицы истинности и вхождение высот в prior без ремонта."""
    if truth.scene_id != scene.scene_id:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "truth scene_id mismatch")
    by_id = dict(truth.heights_mm)
    expected = {nbr.neighbor_id: nbr for nbr in scene.neighbors}
    if set(by_id) != set(expected):
        raise UrgentRefusal(RefusalCode.TRUTH_INCOMPLETE, "truth neighbor IDs mismatch")
    for nid, nbr in expected.items():
        val = by_id[nid]
        if val < nbr.lo_mm or val > nbr.hi_mm:
            msg = f"{nid}: {val} not in [{nbr.lo_mm},{nbr.hi_mm}]"
            raise UrgentRefusal(RefusalCode.PRIOR_MISS, msg)
    return by_id


def public_view(scene: UrgentScene, state: Any) -> PublicView:
    """Строит открытое представление сцены без полей истины."""
    bounds_map = {nid: (lo, hi) for nid, lo, hi in state.bounds}
    updated = tuple(
        NeighborInterval(n.neighbor_id, n.polygons, n.base_mm, *bounds_map[n.neighbor_id])
        for n in sorted(scene.neighbors, key=lambda item: item.neighbor_id)
    )
    return PublicView(
        scene_id=scene.scene_id,
        scene_hash=scene.scene_hash(),
        pool_hash=scene.pool_hash(),
        neighbors=updated,
        candidates=tuple(sorted(scene.candidates, key=lambda item: item.candidate_id)),
    )

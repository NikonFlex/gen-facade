"""Чтение снимков, декодеры BAG/3DBAG/AHN DTM, автомат Run и сетевой адаптер."""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import math
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from enum import Enum
from fractions import Fraction
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Any

from PIL import Image
from PIL.TiffImagePlugin import TiffImageFile
from shapely import STRtree
from shapely.geometry import Point, Polygon

from tools.urgent0.geometry import merged_ray_segments, quadrature_weight_ulx
from tools.urgent0.schema import (
    AuditVerdict,
    CityId,
    DiskSpec,
    FacadeCandidate,
    NeighborInterval,
    PointMM,
    PolygonMM,
    RaySpec,
    RefusalCode,
    RunPhase,
    SiteMeta,
    TruthTable,
    UrgentRefusal,
    UrgentScene,
    load_protocol,
    require_int,
)

_BAG_PREFIX = "NL.IMBAG.Pand."
_REFUSED_STATUS = {401, 403, 406}
_MAX_ZIP_BYTES = 256 * 1024 * 1024
_MAX_RESP_BYTES = load_protocol().network.max_response_bytes
_CRS_RE = re.compile(r"(?:^|[:/])(7415|28992)$")
_TRANSITIONS: dict[RunPhase, frozenset[RunPhase]] = {
    RunPhase.INIT: frozenset({RunPhase.RUNNING}),
    RunPhase.RUNNING: frozenset({RunPhase.SUCCEEDED, RunPhase.FAILED, RunPhase.TIMED_OUT}),
    RunPhase.SUCCEEDED: frozenset(),
    RunPhase.FAILED: frozenset(),
    RunPhase.TIMED_OUT: frozenset(),
}


class _GeomKind(Enum):
    POLYGON = 1
    MULTIPOLYGON = 2


class _BagStatus(Enum):
    IN_USE = 1
    IN_USE_UNMEASURED = 2
    RENOVATION = 3


class _ExtrusionKind(Enum):
    STANDARD = 1


_GEOM_MAP = {"Polygon": _GeomKind.POLYGON, "MultiPolygon": _GeomKind.MULTIPOLYGON}
_ACTIVE_STATUS_MAP = {
    "Pand in gebruik": _BagStatus.IN_USE,
    "Pand in gebruik (niet ingemeten)": _BagStatus.IN_USE_UNMEASURED,
    "Verbouwing pand": _BagStatus.RENOVATION,
}
_EXTRUSION_MAP = {"standard": _ExtrusionKind.STANDARD}


def _round_mm(raw: Any) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int | float | str | Decimal):
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "non-numeric coordinate")
    try:
        dec = Decimal(str(raw))
    except InvalidOperation as exc:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "non-numeric coordinate") from exc
    if not dec.is_finite():
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "non-finite coordinate")
    return int((dec * Decimal(1000)).to_integral_value(rounding=ROUND_HALF_EVEN))


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    phase: RunPhase
    detail: str = ""


def advance(record: RunRecord, target: RunPhase, detail: str = "") -> RunRecord:
    """Единственная функция перехода автомата состояний Run."""
    if target not in _TRANSITIONS[record.phase]:
        raise UrgentRefusal(RefusalCode.PHASE_INVALID, f"{record.phase.value} -> {target.value}")
    return RunRecord(run_id=record.run_id, phase=target, detail=detail)


@dataclass(frozen=True)
class FetchRequest:
    url: str
    allowed_hosts: tuple[str, ...]
    deadline_s: float = 30.0


@dataclass(frozen=True)
class FetchResponse:
    status: int
    content_type: str
    body: bytes
    final_url: str


def _extract_host(url: str) -> str:
    if not url.startswith("https://"):
        raise UrgentRefusal(RefusalCode.ACCESS_DENIED, "https required")
    return url.removeprefix("https://").split("/", 1)[0].split(":", 1)[0].lower()


def _check_fetch_response(resp: FetchResponse, allowed: set[str]) -> FetchResponse:
    if resp.status in _REFUSED_STATUS:
        raise UrgentRefusal(RefusalCode.ACCESS_DENIED, f"http {resp.status}")
    if resp.status == 429:
        raise UrgentRefusal(RefusalCode.RATE_LIMITED, "http 429")
    if _extract_host(resp.final_url) not in allowed:
        raise UrgentRefusal(RefusalCode.ACCESS_DENIED, "redirect outside allowlist")
    if resp.status != 200:
        raise UrgentRefusal(RefusalCode.HOST_UNREACHABLE, f"http {resp.status}")
    if "html" in resp.content_type.lower():
        raise UrgentRefusal(RefusalCode.ACCESS_DENIED, "unexpected html response")
    if len(resp.body) > _MAX_RESP_BYTES:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "response exceeds byte limit")
    return resp


def fetch_url(request: FetchRequest, transport: Any, clock: Any) -> FetchResponse:
    """Выполняет один ограниченный по времени, размеру, типу и allowlist запрос."""
    allowed = {host.lower() for host in request.allowed_hosts}
    if _extract_host(request.url) not in allowed:
        raise UrgentRefusal(RefusalCode.ACCESS_DENIED, "host not allowed")
    t_start = float(clock())
    if request.deadline_s <= 0:
        raise UrgentRefusal(RefusalCode.TIMEOUT, "deadline exhausted")
    try:
        resp: FetchResponse = transport(request.url, request.deadline_s)
    except TimeoutError as exc:
        raise UrgentRefusal(RefusalCode.TIMEOUT, str(exc)) from exc
    if float(clock()) - t_start > request.deadline_s:
        raise UrgentRefusal(RefusalCode.TIMEOUT, "deadline exceeded")
    return _check_fetch_response(resp, allowed)


def https_transport(url: str, timeout_s: float) -> FetchResponse:
    """Транспорт stdlib http.client без сторонних SDK."""
    host, _, path = url.removeprefix("https://").partition("/")
    conn = http.client.HTTPSConnection(host, timeout=timeout_s)
    try:
        conn.request("GET", f"/{path}")
        res = conn.getresponse()
        body = res.read(_MAX_RESP_BYTES + 1)
        return FetchResponse(
            res.status, res.getheader("Content-Type", ""), body, res.getheader("Location", url)
        )
    finally:
        conn.close()


@dataclass(frozen=True)
class SnapshotManifest:
    schema: int
    kind: AuditVerdict
    entries: tuple[dict[str, Any], ...]
    sources: dict[str, str]


def _check_zip_path(raw_path: str) -> None:
    if not raw_path or raw_path.startswith("/") or "\\" in raw_path:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"unsafe zip path {raw_path}")
    if ".." in PurePosixPath(raw_path).parts:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"zip-slip {raw_path}")


def _check_zip_infolist(zf: zipfile.ZipFile) -> set[str]:
    seen: set[str] = set()
    total_size = 0
    for info in zf.infolist():
        _check_zip_path(info.filename)
        if info.filename in seen:
            raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate zip entry {info.filename}")
        seen.add(info.filename)
        total_size += info.file_size
        if total_size > _MAX_ZIP_BYTES:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "zip exceeds size cap")
    return seen


def _verify_archive_entries(zf: zipfile.ZipFile, entries: list[dict[str, Any]]) -> dict[str, bytes]:
    phys_names = _check_zip_infolist(zf)
    payload: dict[str, bytes] = {}
    for entry in entries:
        rel_path = str(entry["path"])
        _check_zip_path(rel_path)
        if rel_path in payload:
            raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate manifest path {rel_path}")
        if rel_path not in phys_names:
            raise UrgentRefusal(RefusalCode.MISSING_FILE, f"missing {rel_path}")
        data = zf.read(rel_path)
        if len(data) != int(entry["size"]) or hashlib.sha256(data).hexdigest() != str(
            entry["sha256"]
        ):
            raise UrgentRefusal(RefusalCode.DIGEST_MISMATCH, f"corrupt {rel_path}")
        payload[rel_path] = data
    if phys_names != ({"manifest.json"} | set(payload)):
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "unlisted zip entries")
    return payload


def read_snapshot(path: Path, expected_sha256: str) -> tuple[SnapshotManifest, dict[str, bytes]]:
    """Читает архив снимка, проверяя внешний и каждый внутренний SHA-256."""
    if not path.is_file():
        raise UrgentRefusal(RefusalCode.MISSING_FILE, str(path))
    raw_zip = path.read_bytes()
    actual = hashlib.sha256(raw_zip).hexdigest()
    if actual != expected_sha256:
        raise UrgentRefusal(RefusalCode.DIGEST_MISMATCH, f"{actual} != {expected_sha256}")
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
        _check_zip_infolist(zf)
        meta = json.loads(zf.read("manifest.json").decode("utf-8"))
        raw_entries = (
            meta.get("entries") if meta.get("entries") is not None else meta.get("objects", [])
        )
        payload = _verify_archive_entries(zf, list(raw_entries))
    return (
        SnapshotManifest(
            int(meta["schema"]),
            AuditVerdict(meta["kind"]),
            tuple(raw_entries),
            dict(meta.get("sources", {})),
        ),
        payload,
    )


@dataclass(frozen=True)
class BagBuilding:
    bag_id: str
    status: str
    polygons: tuple[PolygonMM, ...]


@dataclass(frozen=True)
class BagDataset:
    active: tuple[BagBuilding, ...]
    inactive_counts: tuple[tuple[str, int], ...]


def _parse_ring(coords: Any) -> tuple[PointMM, ...]:
    ok = (
        isinstance(coords, list)
        and len(coords) >= 3
        and all(isinstance(pt, list) and len(pt) >= 2 for pt in coords)
    )
    if not ok:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "invalid ring coordinates")
    pts = [PointMM(_round_mm(pt[0]), _round_mm(pt[1])) for pt in coords]
    return tuple(pts if pts[0] == pts[-1] else [*pts, pts[0]])


def _parse_poly(poly: Any) -> PolygonMM:
    if not isinstance(poly, list) or not poly:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "invalid polygon coordinates")
    return PolygonMM(_parse_ring(poly[0]), tuple(_parse_ring(h) for h in poly[1:]))


def _parse_geometry(geom: dict[str, Any]) -> tuple[PolygonMM, ...]:
    kind = _GEOM_MAP.get(str(geom.get("type", "")))
    coords = geom.get("coordinates")
    if kind is _GeomKind.POLYGON:
        return (_parse_poly(coords),)
    if kind is _GeomKind.MULTIPOLYGON and isinstance(coords, list) and coords:
        return tuple(_parse_poly(poly) for poly in coords)
    raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "unsupported GeoJSON geometry")


def _has_next_link(links: list[dict[str, Any]]) -> bool:
    return any(str(link.get("rel", "")) == "next" for link in links)


def _require_dict(val: Any, name: str) -> dict[str, Any]:
    if not isinstance(val, dict):
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"{name} must be object")
    return val


def _require_dict_list(val: Any, name: str) -> list[dict[str, Any]]:
    if not isinstance(val, list) or not all(isinstance(x, dict) for x in val):
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"{name} must be list of objects")
    return val


def decode_bag(raw: bytes) -> BagDataset:
    """Декодирует BAG GeoJSON с сохранением ведущих нулей идентификаторов."""
    data = _require_dict(json.loads(raw.decode("utf-8")), "BAG payload")
    if data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "invalid BAG FeatureCollection")
    if _has_next_link(_require_dict_list(data.get("links", []), "BAG links")):
        raise UrgentRefusal(RefusalCode.PAGINATION_INCOMPLETE, "unexhausted BAG pagination")
    feats = _require_dict_list(data["features"], "BAG features")
    if "numberReturned" in data and require_int(data["numberReturned"], "numberReturned") != len(
        feats
    ):
        raise UrgentRefusal(RefusalCode.PAGINATION_INCOMPLETE, "BAG numberReturned mismatch")
    active: list[BagBuilding] = []
    inactive: Counter[str] = Counter()
    seen: set[str] = set()
    for feat in feats:
        props = _require_dict(feat.get("properties"), "BAG properties")
        bag_id, status = str(props.get("identificatie", "")), str(props.get("status", ""))
        if not bag_id or bag_id in seen:
            code = RefusalCode.ID_CONFLICT if bag_id else RefusalCode.SCHEMA_INVALID
            raise UrgentRefusal(code, f"invalid BAG id {bag_id}")
        seen.add(bag_id)
        if status not in _ACTIVE_STATUS_MAP:
            inactive[status] += 1
            continue
        geom = _require_dict(feat.get("geometry"), "BAG geometry")
        active.append(BagBuilding(bag_id, status, _parse_geometry(geom)))
    return BagDataset(tuple(active), tuple(sorted(inactive.items())))


@dataclass(frozen=True)
class Bag3DRecord:
    bag_id: str
    ground_mm: int
    roof_70p_mm: int
    height_mm: int
    quality_flag: bool


@dataclass(frozen=True)
class Bag3DDataset:
    records: tuple[Bag3DRecord, ...]
    number_matched: int


def _extract_3dbag_record(feat: dict[str, Any]) -> Bag3DRecord | None:
    fid = str(feat.get("id", ""))
    if not fid.startswith(_BAG_PREFIX):
        return None
    bag_id = fid.removeprefix(_BAG_PREFIX)
    city_objs = _require_dict(feat.get("CityObjects"), "CityObjects")
    obj = _require_dict(city_objs.get(fid), f"CityObjects[{fid}]")
    attrs = _require_dict(obj.get("attributes"), f"attributes[{fid}]")
    attr_id = attrs.get("identificatie")
    if attr_id is not None and str(attr_id) != fid:
        raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"3DBAG id mismatch {fid}")
    if _EXTRUSION_MAP.get(str(attrs.get("b3_extrusie", ""))) is not _ExtrusionKind.STANDARD:
        return None
    if (
        bool(attrs.get("b3_pw_onvoldoende", True))
        or str(attrs.get("b3_val3dity_lod12", "")) != "[]"
    ):
        return None
    g_raw, t_raw = attrs.get("b3_h_maaiveld"), attrs.get("b3_h_dak_70p")
    if g_raw is None or t_raw is None:
        return None
    g_mm, t_mm = _round_mm(g_raw), _round_mm(t_raw)
    if t_mm <= g_mm:
        return None
    return Bag3DRecord(
        bag_id, g_mm, t_mm, t_mm - g_mm, bool(attrs.get("b3_kwaliteitsindicator", False))
    )


def _check_3dbag_crs(doc: dict[str, Any]) -> None:
    meta = _require_dict(doc.get("metadata"), "3DBAG metadata")
    nested = _require_dict(meta.get("metadata"), "3DBAG nested metadata")
    crs = nested.get("referenceSystem")
    if not isinstance(crs, str) or not crs.strip() or _CRS_RE.search(crs.strip()) is None:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"unexpected 3DBAG CRS {crs}")


def _check_3dbag_geom(feat: dict[str, Any]) -> None:
    fid = str(feat.get("id", ""))
    city_objs = _require_dict(feat.get("CityObjects"), "CityObjects")
    has_lod12 = False
    matched = ((k, v) for k, v in city_objs.items() if k == fid or k.startswith(f"{fid}-"))
    for key, raw_obj in matched:
        obj = _require_dict(raw_obj, f"CityObjects[{key}]")
        if "geometry" not in obj:
            continue
        geom = obj.get("geometry")
        if not isinstance(geom, list):
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"invalid geometry list for {key}")
        has_lod12 = has_lod12 or any(
            isinstance(g, dict) and str(g.get("lod", "")) == "1.2" for g in geom
        )
    if not has_lod12:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "missing LoD1.2 geometry")


def _decode_3dbag_page(raw: bytes) -> tuple[list[dict[str, Any]], int, int, bool]:
    doc = _require_dict(json.loads(raw.decode("utf-8")), "3DBAG page")
    if not isinstance(doc.get("features"), list) or "numberMatched" not in doc:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "invalid 3DBAG page")
    if "numberReturned" not in doc:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "missing 3DBAG numberReturned")
    _check_3dbag_crs(doc)
    matched = require_int(doc["numberMatched"], "numberMatched")
    feats = _require_dict_list(doc["features"], "3DBAG features")
    for feat in feats:
        _check_3dbag_geom(feat)
    returned = require_int(doc["numberReturned"], "numberReturned")
    if returned != len(feats):
        raise UrgentRefusal(RefusalCode.PAGINATION_INCOMPLETE, "3DBAG numberReturned mismatch")
    links = _require_dict_list(doc.get("links", []), "3DBAG links")
    return feats, matched, returned, _has_next_link(links)


def decode_3dbag_pages(pages: list[bytes]) -> Bag3DDataset:
    """Декодирует страницы 3DBAG и проверяет полноту и отсутствие дублей."""
    if not pages:
        raise UrgentRefusal(RefusalCode.PAGINATION_INCOMPLETE, "no 3DBAG pages")
    by_id: dict[str, Bag3DRecord] = {}
    seen_ids: set[str] = set()
    total_returned = expected_matched = 0
    last_has_next = False
    for raw in pages:
        feats, matched, returned, last_has_next = _decode_3dbag_page(raw)
        expected_matched = max(expected_matched, matched)
        total_returned += returned
        for feat in feats:
            fid = str(feat.get("id", ""))
            if fid in seen_ids:
                raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate 3DBAG feature {fid}")
            seen_ids.add(fid)
            rec = _extract_3dbag_record(feat)
            if rec is not None:
                by_id[rec.bag_id] = rec
    if last_has_next or total_returned != expected_matched or len(seen_ids) != expected_matched:
        raise UrgentRefusal(RefusalCode.PAGINATION_INCOMPLETE, "incomplete 3DBAG pagination")
    return Bag3DDataset(tuple(by_id[key] for key in sorted(by_id)), expected_matched)


@dataclass(frozen=True)
class DtmRaster:
    width: int
    height: int
    origin_x_mm: int
    origin_y_mm: int
    scale_x_mm: int
    scale_y_mm: int
    values_mm: tuple[int | None, ...]


def _dtm_cell_mm(val: float, nodata: float) -> int | None:
    if not math.isfinite(val) or math.isclose(val, nodata, rel_tol=1e-6, abs_tol=1e-6):
        return None
    val_mm = _round_mm(val)
    return val_mm if -8_000 <= val_mm <= 322_000 else None


def decode_dtm_tiff(raw: bytes) -> DtmRaster:
    """Декодирует GeoTIFF AHN DTM с проверкой геопривязки и тега NoData 42113."""
    with Image.open(io.BytesIO(raw)) as img:
        if not isinstance(img, TiffImageFile):
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "expected GeoTIFF image")
        tags = img.tag_v2
        if not {33550, 33922, 42113}.issubset(tags.keys()):
            raise UrgentRefusal(
                RefusalCode.SCHEMA_INVALID, "missing GeoTIFF tags 33550/33922/42113"
            )
        scale, tie, nodata = tags[33550], tags[33922], float(tags[42113])
        width, height = img.size
        pixels = list(img.get_flattened_data())
    values = tuple(
        _dtm_cell_mm(float(px), nodata) if isinstance(px, int | float) else None for px in pixels
    )
    return DtmRaster(
        width,
        height,
        _round_mm(tie[3]),
        _round_mm(tie[4]),
        _round_mm(scale[0]),
        _round_mm(scale[1]),
        values,
    )


def dtm_valid_in_disk(raster: DtmRaster, cx_mm: int, cy_mm: int, radius_mm: int) -> int:
    """Считает валидные центры пикселей DTM в замкнутом диске."""
    lim_sq = radius_mm * radius_mm
    r_lo = max(0, (raster.origin_y_mm - cy_mm - radius_mm) // raster.scale_y_mm - 1)
    r_hi = min(raster.height, (raster.origin_y_mm - cy_mm + radius_mm) // raster.scale_y_mm + 2)
    c_lo = max(0, (cx_mm - radius_mm - raster.origin_x_mm) // raster.scale_x_mm - 1)
    c_hi = min(raster.width, (cx_mm + radius_mm - raster.origin_x_mm) // raster.scale_x_mm + 2)
    count = 0
    for row in range(r_lo, r_hi):
        py_mm = raster.origin_y_mm - row * raster.scale_y_mm - raster.scale_y_mm // 2
        dy = py_mm - cy_mm
        if dy * dy > lim_sq:
            continue
        base = row * raster.width
        count += sum(
            1
            for col in range(c_lo, c_hi)
            if raster.values_mm[base + col] is not None
            and (raster.origin_x_mm + col * raster.scale_x_mm + raster.scale_x_mm // 2 - cx_mm) ** 2
            + dy * dy
            <= lim_sq
        )
    return count


def ray_hits_host(
    ray: RaySpec,
    host_polys: tuple[PolygonMM, ...],
    base_mm: int,
    roof_mm: int,
    disk: DiskSpec,
) -> bool:
    """Проверяет повторный вход луча в контур здания-хозяина внутри диска."""
    ox, oy = Fraction(ray.origin_half_mm[0], 2), Fraction(ray.origin_half_mm[1], 2)
    vx, vy, vz = ray.direction_mm
    ax, ay = Fraction(disk.anchor_half_mm[0], 2), Fraction(disk.anchor_half_mm[1], 2)
    lim_sq = Fraction(disk.radius_mm * disk.radius_mm)
    for poly in host_polys:
        for seg_a, _seg_b in merged_ray_segments((ox, oy), (Fraction(vx), Fraction(vy)), poly):
            if seg_a <= 0:
                continue
            dx, dy = ox + seg_a * vx - ax, oy + seg_a * vy - ay
            if dx * dx + dy * dy > lim_sq:
                continue
            if ray.origin_z_mm + seg_a * vz <= roof_mm and (vz > 0 or ray.origin_z_mm >= base_mm):
                return True
    return False


@dataclass(frozen=True)
class CityAuditMetrics:
    city: CityId
    tile_count: int
    unique_neighbors_total: int
    unique_neighbors_with_height: int
    pair_total: int
    pair_with_height: int
    positions_total: int
    positions_complete_40m: int
    positions_with_dtm3: int
    hosts_complete: int
    tiles_with_complete_hosts: int
    overlap_scenes: int
    undecided_hosts: int


@dataclass(frozen=True)
class _TilePos:
    tile_id: str
    host_id: str
    mx_half: int
    my_half: int
    edge_vec: tuple[int, int]
    nbr_ids: tuple[str, ...]
    dtm_ok: bool


@dataclass(frozen=True)
class _DecodedTile:
    tile_id: str
    center_mm: tuple[int, int]
    bag: BagDataset
    b3_map: dict[str, Bag3DRecord]
    dtm: DtmRaster


def _poly_to_shapely(poly: PolygonMM) -> Polygon:
    return Polygon(
        [(p.x_mm, p.y_mm) for p in poly.outer], [[(p.x_mm, p.y_mm) for p in h] for h in poly.holes]
    )


def _query_pos_neighbors(
    pt: Point,
    host_id: str,
    spatial: tuple[STRtree, list[Polygon], list[str]],
    radius_mm: int,
) -> tuple[str, ...] | None:
    tree, geom_list, owner_ids = spatial
    nbr_set: set[str] = set()
    for idx in tree.query(pt.buffer(radius_mm)):
        oid = owner_ids[int(idx)]
        if oid == host_id:
            continue
        dist = geom_list[int(idx)].distance(pt)
        if dist < 200.0:
            return None
        if dist <= radius_mm:
            nbr_set.add(oid)
    return tuple(sorted(nbr_set)) if nbr_set else None


def _edge_candidate(
    tile: _DecodedTile,
    host_id: str,
    edge: tuple[PointMM, PointMM],
    spatial_radius: tuple[tuple[STRtree, list[Polygon], list[str]], int],
) -> _TilePos | None:
    spatial, radius_mm = spatial_radius
    a, b = edge
    dx, dy = b.x_mm - a.x_mm, b.y_mm - a.y_mm
    if dx * dx + dy * dy < 4000 * 4000:
        return None
    mx_h, my_h = a.x_mm + b.x_mm, a.y_mm + b.y_mm
    mx, my = mx_h / 2.0, my_h / 2.0
    if (mx - tile.center_mm[0]) ** 2 + (my - tile.center_mm[1]) ** 2 >= radius_mm * radius_mm:
        return None
    nbrs = _query_pos_neighbors(Point(mx, my), host_id, spatial, radius_mm)
    if nbrs is None:
        return None
    dtm_ok = dtm_valid_in_disk(tile.dtm, mx_h // 2, my_h // 2, 5000) >= 3
    return _TilePos(tile.tile_id, host_id, mx_h, my_h, (dx, dy), nbrs, dtm_ok)


def _tile_positions(tile: _DecodedTile, radius_mm: int) -> list[_TilePos]:
    shapes = {b.bag_id: [_poly_to_shapely(p) for p in b.polygons] for b in tile.bag.active}
    geom_list = [sp for sps in shapes.values() for sp in sps]
    owner_ids = [oid for oid, sps in shapes.items() for _ in sps]
    spatial_radius = ((STRtree(geom_list), geom_list, owner_ids), radius_mm)
    edges = [
        (b.bag_id, edge)
        for b in tile.bag.active
        for poly in b.polygons
        for edge in pairwise(poly.outer)
    ]
    return [
        pos
        for host_id, edge in edges
        if (pos := _edge_candidate(tile, host_id, edge, spatial_radius)) is not None
    ]


def _make_rays(mx_h: int, my_h: int, host_g: int, normal: tuple[int, int]) -> tuple[RaySpec, ...]:
    nx, ny = normal
    w_fwd = quadrature_weight_ulx(1_440_000, 2000, 500, 2062)
    w_up = quadrature_weight_ulx(2_520_000, 2000, 2400, 3124)
    w_c2 = quadrature_weight_ulx(3_600_000, 2000, 800, 2154)
    return (
        RaySpec("r_fwd", "C1", "R1", (mx_h, my_h), host_g + 2000, (nx, ny, 250), w_fwd, 1_440_000),
        RaySpec("r_up", "C1", "R1", (mx_h, my_h), host_g + 2000, (nx, ny, 1200), w_up, 2_520_000),
        RaySpec("r_c2", "C2", "R1", (mx_h, my_h), host_g + 2000, (nx, ny, 400), w_c2, 3_600_000),
    )


def _make_site(pos: _TilePos, host_g: int, radius_mm: int) -> tuple[SiteMeta, tuple[int, int]]:
    dx, dy = pos.edge_vec
    length = math.hypot(dx, dy)
    nx, ny = int(round((dy / length) * 1000)), int(round((-dx / length) * 1000))
    tx, ty = int(round((-dx / length) * 2400)), int(round((-dy / length) * 2400))
    seg = ((pos.mx_half - tx, pos.my_half - ty), (pos.mx_half + tx, pos.my_half + ty))
    site = SiteMeta(
        "EPSG:28992",
        (pos.mx_half, pos.my_half),
        (nx, ny),
        host_g + 300,
        radius_mm,
        physics_version="probe-3ray-synthetic",
        facade_segment_half_mm=seg,
    )
    return site, (nx, ny)


def _build_scene_from_pos(
    city: CityId,
    pos: _TilePos,
    bmap: dict[str, BagBuilding],
    b3_map: dict[str, Bag3DRecord],
) -> tuple[UrgentScene, TruthTable] | None:
    proto = load_protocol()
    radius_mm = proto.geometry.radius_mm
    host_rec = b3_map[pos.host_id]
    site, normal = _make_site(pos, host_rec.ground_mm, radius_mm)
    rays = _make_rays(pos.mx_half, pos.my_half, host_rec.ground_mm, normal)
    disk = DiskSpec((pos.mx_half, pos.my_half), radius_mm)
    host_polys = bmap[pos.host_id].polygons
    if any(
        ray_hits_host(r, host_polys, host_rec.ground_mm, host_rec.roof_70p_mm, disk) for r in rays
    ):
        return None
    nbrs = tuple(
        NeighborInterval(nid, bmap[nid].polygons, b3_map[nid].ground_mm, 0, 300_000)
        for nid in pos.nbr_ids
    )
    thr_ulx = proto.light.threshold_ulx
    cands = (
        FacadeCandidate("C1", (("R1", thr_ulx),)),
        FacadeCandidate("C2", (("R1", thr_ulx * 2),)),
    )
    scene_id = f"{city.value}_{pos.tile_id}_{pos.host_id}"
    truth = TruthTable(scene_id, tuple((n, b3_map[n].height_mm) for n in pos.nbr_ids))
    return UrgentScene(scene_id, site, nbrs, cands, rays), truth


def _decode_tile(city: CityId, tname: str, payload: dict[str, bytes]) -> _DecodedTile:
    tdir = f"{city.value}/{tname}/"
    try:
        bag = decode_bag(payload[f"{tdir}bag.geojson"])
        pages = [
            payload[p]
            for p in sorted(payload)
            if p.startswith(f"{tdir}3dbag-") and p.endswith(".json")
        ]
        b3_map = {rec.bag_id: rec for rec in decode_3dbag_pages(pages).records}
        dtm = decode_dtm_tiff(payload[f"{tdir}dtm.tif"])
    except KeyError as exc:
        raise UrgentRefusal(RefusalCode.MISSING_FILE, f"missing tile file {exc}") from exc
    except (json.JSONDecodeError, ValueError, OSError) as exc:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"corrupt tile {tdir}: {exc}") from exc
    center = (
        dtm.origin_x_mm + (dtm.width * dtm.scale_x_mm) // 2,
        dtm.origin_y_mm - (dtm.height * dtm.scale_y_mm) // 2,
    )
    return _DecodedTile(tname, center, bag, b3_map, dtm)


def _rank_key(pos: _TilePos) -> str:
    return hashlib.sha256(f"{load_protocol().protocol_version}:{pos.host_id}".encode()).hexdigest()


def _accumulate_tile(
    tile: _DecodedTile,
    radius_mm: int,
    hosts_ok: dict[str, tuple[_TilePos, dict[str, BagBuilding], dict[str, Bag3DRecord]]],
    acc: dict[str, Any],
) -> None:
    bmap = {b.bag_id: b for b in tile.bag.active}
    for pos in _tile_positions(tile, radius_mm):
        known = [nid for nid in pos.nbr_ids if nid in tile.b3_map]
        acc["pos_all"] += 1
        acc["pos_dtm"] += int(pos.dtm_ok)
        acc["pair_all"] += len(pos.nbr_ids)
        acc["pair_ok"] += len(known)
        acc["uniq_all"].update(pos.nbr_ids)
        acc["uniq_ok"].update(known)
        if len(known) == len(pos.nbr_ids) and pos.host_id in tile.b3_map:
            acc["pos_comp"] += 1
            if pos.dtm_ok:
                acc["tiles_ok"].add(tile.tile_id)
                hosts_ok.setdefault(pos.host_id, (pos, bmap, tile.b3_map))


def _metrics_from_acc(
    city: CityId,
    tile_count: int,
    hosts_count: int,
    acc: dict[str, Any],
) -> CityAuditMetrics:
    return CityAuditMetrics(
        city,
        tile_count,
        len(acc["uniq_all"]),
        len(acc["uniq_ok"]),
        acc["pair_all"],
        acc["pair_ok"],
        acc["pos_all"],
        acc["pos_comp"],
        acc["pos_dtm"],
        hosts_count,
        len(acc["tiles_ok"]),
        0,
        0,
    )


def audit_city_from_snapshot(
    city: CityId,
    payload: dict[str, bytes],
    radius_mm: int = 40_000,
) -> tuple[CityAuditMetrics, list[tuple[UrgentScene, TruthTable]]]:
    """Выполняет статический аудит одного города из проверенного снимка."""
    prefix = f"{city.value}/"
    tile_names = sorted({p.split("/")[1] for p in payload if p.startswith(prefix)})
    if not tile_names:
        raise UrgentRefusal(RefusalCode.MISSING_FILE, f"no tiles for {city.value}")
    hosts_ok: dict[str, tuple[_TilePos, dict[str, BagBuilding], dict[str, Bag3DRecord]]] = {}
    acc: dict[str, Any] = {
        "uniq_all": set(),
        "uniq_ok": set(),
        "tiles_ok": set(),
        "pair_all": 0,
        "pair_ok": 0,
        "pos_all": 0,
        "pos_comp": 0,
        "pos_dtm": 0,
    }
    for tname in tile_names:
        _accumulate_tile(_decode_tile(city, tname, payload), radius_mm, hosts_ok, acc)
    selected = sorted(hosts_ok.values(), key=lambda item: _rank_key(item[0]))[:6]
    scenes = [
        built
        for pos, bmap, b3_map in selected
        if (built := _build_scene_from_pos(city, pos, bmap, b3_map)) is not None
    ]
    return _metrics_from_acc(city, len(tile_names), len(hosts_ok), acc), scenes

"""Чтение снимков, декодеры BAG/3DBAG/AHN DTM, автомат Run и сетевой адаптер."""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import math
import zipfile
from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from enum import Enum
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Any

from PIL import Image
from PIL.TiffImagePlugin import TiffImageFile
from shapely import STRtree
from shapely.geometry import Point, Polygon

from tools.urgent0.schema import (
    AuditVerdict,
    CityId,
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
)

_BAG_PREFIX = "NL.IMBAG.Pand."
_REFUSED_STATUS = {401, 403, 406}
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


_GEOM_MAP = {
    "Polygon": _GeomKind.POLYGON,
    "MultiPolygon": _GeomKind.MULTIPOLYGON,
}
_ACTIVE_STATUS_MAP = {
    "Pand in gebruik": _BagStatus.IN_USE,
    "Pand in gebruik (niet ingemeten)": _BagStatus.IN_USE_UNMEASURED,
    "Verbouwing pand": _BagStatus.RENOVATION,
}
_EXTRUSION_MAP = {"standard": _ExtrusionKind.STANDARD}


def _round_mm(raw: Any) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int | float | str | Decimal):
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "non-numeric coordinate")
    dec = Decimal(str(raw))
    if not dec.is_finite():
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "non-finite coordinate")
    return int((dec * Decimal(1000)).to_integral_value(rounding=ROUND_HALF_EVEN))


def _round_half_mm(val_mm: int) -> int:
    return val_mm * 2


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    phase: RunPhase
    detail: str = ""


def advance(record: RunRecord, target: RunPhase, detail: str = "") -> RunRecord:
    """Единственная функция перехода автомата состояний Run."""
    if target not in _TRANSITIONS[record.phase]:
        raise UrgentRefusal(
            RefusalCode.PHASE_INVALID,
            f"{record.phase.value} -> {target.value} forbidden",
        )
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
    rest = url.removeprefix("https://")
    authority = rest.split("/", 1)[0]
    return authority.split(":", 1)[0].lower()


def fetch_url(
    request: FetchRequest,
    transport: Any,
    clock: Any,
) -> FetchResponse:
    """Выполняет один ограниченный по времени и allowlist запрос."""
    allowed = {host.lower() for host in request.allowed_hosts}
    if _extract_host(request.url) not in allowed:
        raise UrgentRefusal(RefusalCode.ACCESS_DENIED, "host not allowed")
    t_start = float(clock())
    try:
        resp: FetchResponse = transport(request.url, request.deadline_s)
    except TimeoutError as exc:
        raise UrgentRefusal(RefusalCode.TIMEOUT, str(exc)) from exc
    if float(clock()) - t_start > request.deadline_s:
        raise UrgentRefusal(RefusalCode.TIMEOUT, "deadline exceeded")
    if resp.status in _REFUSED_STATUS:
        raise UrgentRefusal(RefusalCode.ACCESS_DENIED, f"http {resp.status}")
    if resp.status == 429:
        raise UrgentRefusal(RefusalCode.RATE_LIMITED, "http 429")
    if _extract_host(resp.final_url) not in allowed:
        raise UrgentRefusal(RefusalCode.ACCESS_DENIED, "redirect outside allowlist")
    if resp.status != 200:
        raise UrgentRefusal(RefusalCode.HOST_UNREACHABLE, f"http {resp.status}")
    return resp


def https_transport(url: str, timeout_s: float) -> FetchResponse:
    """Транспорт stdlib http.client без сторонних SDK."""
    rest = url.removeprefix("https://")
    host, _, path = rest.partition("/")
    conn = http.client.HTTPSConnection(host, timeout=timeout_s)
    try:
        conn.request("GET", f"/{path}")
        res = conn.getresponse()
        body = res.read(16_777_216 + 1)
        ctype = res.getheader("Content-Type", "")
        final = res.getheader("Location", url)
        return FetchResponse(res.status, ctype, body, final)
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
    parts = PurePosixPath(raw_path).parts
    if ".." in parts:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"zip-slip {raw_path}")


def _verify_archive_entries(
    zf: zipfile.ZipFile,
    entries: list[dict[str, Any]],
) -> dict[str, bytes]:
    payload: dict[str, bytes] = {}
    for entry in entries:
        rel_path = str(entry["path"])
        _check_zip_path(rel_path)
        if rel_path in payload:
            raise UrgentRefusal(RefusalCode.ID_CONFLICT, f"duplicate zip path {rel_path}")
        if rel_path not in zf.namelist():
            raise UrgentRefusal(RefusalCode.MISSING_FILE, f"missing {rel_path}")
        data = zf.read(rel_path)
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != int(entry["size"]) or digest != str(entry["sha256"]):
            raise UrgentRefusal(RefusalCode.DIGEST_MISMATCH, f"corrupt {rel_path}")
        payload[rel_path] = data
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
        for member in zf.namelist():
            _check_zip_path(member)
        meta = json.loads(zf.read("manifest.json").decode("utf-8"))
        raw_entries = meta.get("entries")
        if raw_entries is None:
            raw_entries = meta.get("objects", [])
        payload = _verify_archive_entries(zf, list(raw_entries))
    verdict = AuditVerdict(meta["kind"])
    manifest = SnapshotManifest(
        schema=int(meta["schema"]),
        kind=verdict,
        entries=tuple(raw_entries),
        sources=dict(meta.get("sources", {})),
    )
    return manifest, payload


@dataclass(frozen=True)
class BagBuilding:
    bag_id: str
    status: str
    polygons: tuple[PolygonMM, ...]


@dataclass(frozen=True)
class BagDataset:
    active: tuple[BagBuilding, ...]
    inactive_counts: tuple[tuple[str, int], ...]


def _parse_ring(coords: list[list[float]]) -> tuple[PointMM, ...]:
    pts = [PointMM(_round_mm(pt[0]), _round_mm(pt[1])) for pt in coords]
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    return tuple(pts)


def _parse_geometry(geom: dict[str, Any]) -> tuple[PolygonMM, ...]:
    kind = _GEOM_MAP.get(str(geom.get("type", "")))
    coords = geom.get("coordinates", [])
    if kind is _GeomKind.POLYGON:
        return (PolygonMM(_parse_ring(coords[0]), tuple(_parse_ring(h) for h in coords[1:])),)
    if kind is _GeomKind.MULTIPOLYGON:
        return tuple(
            PolygonMM(_parse_ring(poly[0]), tuple(_parse_ring(h) for h in poly[1:]))
            for poly in coords
        )
    raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "unsupported GeoJSON geometry")


def decode_bag(raw: bytes) -> BagDataset:
    """Декодирует BAG GeoJSON с сохранением ведущих нулей идентификаторов."""
    data = json.loads(raw.decode("utf-8"))
    active: list[BagBuilding] = []
    inactive: Counter[str] = Counter()
    for feat in data.get("features", []):
        props = feat.get("properties", {})
        bag_id = str(props.get("identificatie", ""))
        status = str(props.get("status", ""))
        if not bag_id:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "empty BAG identificatie")
        if status not in _ACTIVE_STATUS_MAP:
            inactive[status] += 1
            continue
        polys = _parse_geometry(feat.get("geometry", {}))
        active.append(BagBuilding(bag_id=bag_id, status=status, polygons=polys))
    return BagDataset(active=tuple(active), inactive_counts=tuple(sorted(inactive.items())))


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
    city_obj = feat.get("CityObjects", {}).get(fid, {})
    attrs = city_obj.get("attributes", {})
    extrusie = _EXTRUSION_MAP.get(str(attrs.get("b3_extrusie", "")))
    if extrusie is not _ExtrusionKind.STANDARD:
        return None
    if bool(attrs.get("b3_pw_onvoldoende", True)):
        return None
    if str(attrs.get("b3_val3dity_lod12", "")) != "[]":
        return None
    g_raw = attrs.get("b3_h_maaiveld")
    t_raw = attrs.get("b3_h_dak_70p")
    if g_raw is None or t_raw is None:
        return None
    g_mm, t_mm = _round_mm(g_raw), _round_mm(t_raw)
    if t_mm <= g_mm:
        return None
    return Bag3DRecord(
        bag_id=bag_id,
        ground_mm=g_mm,
        roof_70p_mm=t_mm,
        height_mm=t_mm - g_mm,
        quality_flag=bool(attrs.get("b3_kwaliteitsindicator", False)),
    )


def _has_next_link(links: list[dict[str, Any]]) -> bool:
    return any(str(link.get("rel", "")) == "next" for link in links)


def decode_3dbag_pages(pages: list[bytes]) -> Bag3DDataset:
    """Декодирует страницы 3DBAG и проверяет полноту пагинации."""
    if not pages:
        raise UrgentRefusal(RefusalCode.PAGINATION_INCOMPLETE, "no 3DBAG pages")
    by_id: dict[str, Bag3DRecord] = {}
    seen_ids: set[str] = set()
    total_returned = 0
    expected_matched = 0
    last_has_next = False
    for raw in pages:
        doc = json.loads(raw.decode("utf-8"))
        matched = int(doc.get("numberMatched", 0))
        expected_matched = max(expected_matched, matched)
        feats = doc.get("features", [])
        total_returned += int(doc.get("numberReturned", len(feats)))
        last_has_next = _has_next_link(doc.get("links", []))
        for feat in feats:
            fid = str(feat.get("id", ""))
            seen_ids.add(fid)
            rec = _extract_3dbag_record(feat)
            if rec is not None:
                by_id[rec.bag_id] = rec
    if last_has_next or total_returned < expected_matched or len(seen_ids) < expected_matched:
        raise UrgentRefusal(RefusalCode.PAGINATION_INCOMPLETE, "incomplete 3DBAG pagination")
    return Bag3DDataset(
        records=tuple(by_id[key] for key in sorted(by_id)),
        number_matched=expected_matched,
    )


@dataclass(frozen=True)
class DtmRaster:
    width: int
    height: int
    origin_x_mm: int
    origin_y_mm: int
    scale_x_mm: int
    scale_y_mm: int
    values_mm: tuple[int | None, ...]


def _dtm_cell_mm(val: float, nodata: float | None) -> int | None:
    if not math.isfinite(val):
        return None
    if nodata is not None and math.isclose(val, nodata, rel_tol=1e-6, abs_tol=1e-6):
        return None
    val_mm = _round_mm(val)
    if val_mm < -8_000 or val_mm > 322_000:
        return None
    return val_mm


def decode_dtm_tiff(raw: bytes) -> DtmRaster:
    """Декодирует GeoTIFF AHN DTM с проверкой геопривязки и тега NoData."""
    with Image.open(io.BytesIO(raw)) as img:
        if not isinstance(img, TiffImageFile):
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "expected GeoTIFF image")
        tags = img.tag_v2
        if 33550 not in tags or 33922 not in tags:
            raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "missing GeoTIFF tags 33550/33922")
        scale = tags[33550]
        tie = tags[33922]
        nodata_raw = tags.get(42113)
        nodata = float(nodata_raw) if nodata_raw is not None else None
        width, height = img.size
        pixels = list(img.get_flattened_data())
    values = tuple(
        _dtm_cell_mm(float(px), nodata) if isinstance(px, int | float) else None
        for px in pixels
    )
    return DtmRaster(
        width=width,
        height=height,
        origin_x_mm=_round_mm(tie[3]),
        origin_y_mm=_round_mm(tie[4]),
        scale_x_mm=_round_mm(scale[0]),
        scale_y_mm=_round_mm(scale[1]),
        values_mm=values,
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
        for col in range(c_lo, c_hi):
            if raster.values_mm[base + col] is None:
                continue
            px_mm = raster.origin_x_mm + col * raster.scale_x_mm + raster.scale_x_mm // 2
            dx = px_mm - cx_mm
            if dx * dx + dy * dy <= lim_sq:
                count += 1
    return count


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
class _TileRaw:
    tile_id: str
    center_x_mm: int
    center_y_mm: int
    bag: BagDataset
    bag3d_map: dict[str, Bag3DRecord]
    dtm: DtmRaster


def _poly_to_shapely(poly: PolygonMM) -> Polygon:
    outer = [(p.x_mm, p.y_mm) for p in poly.outer]
    holes = [[(p.x_mm, p.y_mm) for p in ring] for ring in poly.holes]
    return Polygon(outer, holes)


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


def _tile_positions(
    tile: _TileRaw,
    shapes: dict[str, list[Polygon]],
    radius_mm: int,
) -> list[tuple[str, int, int, tuple[int, int], tuple[str, ...]]]:
    found: list[tuple[str, int, int, tuple[int, int], tuple[str, ...]]] = []
    cx, cy = tile.center_x_mm, tile.center_y_mm
    geom_list = [sp for sps in shapes.values() for sp in sps]
    owner_ids = [oid for oid, sps in shapes.items() for _ in sps]
    spatial = (STRtree(geom_list), geom_list, owner_ids)
    for bldg in tile.bag.active:
        for poly in bldg.polygons:
            for a, b in pairwise(poly.outer):
                dx, dy = b.x_mm - a.x_mm, b.y_mm - a.y_mm
                if dx * dx + dy * dy < 4000 * 4000:
                    continue
                mx_half, my_half = a.x_mm + b.x_mm, a.y_mm + b.y_mm
                mx, my = mx_half / 2.0, my_half / 2.0
                if (mx - cx) ** 2 + (my - cy) ** 2 >= radius_mm * radius_mm:
                    continue
                nbrs = _query_pos_neighbors(Point(mx, my), bldg.bag_id, spatial, radius_mm)
                if nbrs is not None:
                    found.append((bldg.bag_id, mx_half, my_half, (dx, dy), nbrs))
    return found


def _build_scene_from_pos(
    scene_id: str,
    pos: tuple[str, int, int, tuple[int, int], tuple[str, ...]],
    bldg_map: dict[str, BagBuilding],
    b3_map: dict[str, Bag3DRecord],
) -> tuple[UrgentScene, TruthTable]:
    host_id, mx_half, my_half, (dx, dy), nbr_ids = pos
    length = math.hypot(dx, dy)
    nx = int(round((dy / length) * 1000))
    ny = int(round((-dx / length) * 1000))
    host_g = b3_map[host_id].ground_mm
    site = SiteMeta("EPSG:28992", (mx_half, my_half), (nx, ny), host_g + 300, 40_000)
    nbrs = tuple(
        NeighborInterval(nid, bldg_map[nid].polygons, b3_map[nid].ground_mm, 0, 300_000)
        for nid in nbr_ids
    )
    cands = (
        FacadeCandidate("C1", (("R1", 150_000_000),)),
        FacadeCandidate("C2", (("R1", 250_000_000),)),
    )
    rays = (
        RaySpec("r_fwd", "C1", "R1", (mx_half, my_half), host_g + 2000, (nx, ny, 250), 160_000_000),
        RaySpec("r_up", "C1", "R1", (mx_half, my_half), host_g + 2000, (nx, ny, 1200), 100_000_000),
        RaySpec("r_c2", "C2", "R1", (mx_half, my_half), host_g + 2000, (nx, ny, 400), 260_000_000),
    )
    scene = UrgentScene(scene_id, site, nbrs, cands, rays)
    truth = TruthTable(scene_id, tuple((nid, b3_map[nid].height_mm) for nid in nbr_ids))
    return scene, truth


def audit_city_from_snapshot(
    city: CityId,
    payload: dict[str, bytes],
    radius_mm: int = 40_000,
) -> tuple[CityAuditMetrics, list[tuple[UrgentScene, TruthTable]]]:
    """Выполняет статический аудит одного города из проверенного снимка."""
    prefix = f"{city.value}/"
    tile_names = sorted({p.split("/")[1] for p in payload if p.startswith(prefix)})
    uniq_all: set[str] = set()
    uniq_ok: set[str] = set()
    pair_all = pair_ok = pos_all = pos_comp = pos_dtm = 0
    hosts_ok: set[str] = set()
    tiles_ok: set[str] = set()
    scenes: list[tuple[UrgentScene, TruthTable]] = []
    for tname in tile_names:
        tdir = f"{prefix}{tname}/"
        bag = decode_bag(payload[f"{tdir}bag.geojson"])
        pages = [
            payload[p]
            for p in sorted(payload)
            if p.startswith(f"{tdir}3dbag-") and p.endswith(".json")
        ]
        b3 = decode_3dbag_pages(pages)
        b3_map = {rec.bag_id: rec for rec in b3.records}
        dtm = decode_dtm_tiff(payload[f"{tdir}dtm.tif"])
        cx = dtm.origin_x_mm + (dtm.width * dtm.scale_x_mm) // 2
        cy = dtm.origin_y_mm - (dtm.height * dtm.scale_y_mm) // 2
        tile = _TileRaw(tname, cx, cy, bag, b3_map, dtm)
        shapes = {b.bag_id: [_poly_to_shapely(p) for p in b.polygons] for b in bag.active}
        bmap = {b.bag_id: b for b in bag.active}
        positions = _tile_positions(tile, shapes, radius_mm)
        for idx, pos in enumerate(positions):
            host_id, mx_h, my_h, _, nbr_ids = pos
            pos_all += 1
            uniq_all.update(nbr_ids)
            pair_all += len(nbr_ids)
            known = [nid for nid in nbr_ids if nid in b3_map]
            uniq_ok.update(known)
            pair_ok += len(known)
            if len(known) == len(nbr_ids) and host_id in b3_map:
                pos_comp += 1
                if dtm_valid_in_disk(dtm, mx_h // 2, my_h // 2, 5000) >= 3:
                    pos_dtm += 1
                    hosts_ok.add(host_id)
                    tiles_ok.add(tname)
                    if len(scenes) < 6 and idx % 3 == 0:
                        sid = f"{city.value}_{tname}_{host_id}_{idx}"
                        scenes.append(_build_scene_from_pos(sid, pos, bmap, b3_map))
    metrics = CityAuditMetrics(
        city=city,
        tile_count=len(tile_names),
        unique_neighbors_total=len(uniq_all),
        unique_neighbors_with_height=len(uniq_ok),
        pair_total=pair_all,
        pair_with_height=pair_ok,
        positions_total=pos_all,
        positions_complete_40m=pos_comp,
        positions_with_dtm3=pos_dtm,
        hosts_complete=len(hosts_ok),
        tiles_with_complete_hosts=len(tiles_ok),
        overlap_scenes=min(len(scenes), 1),
        undecided_hosts=len(hosts_ok),
    )
    return metrics, scenes

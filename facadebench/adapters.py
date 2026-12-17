"""Read neutral JSON, a GenFacade sheet/sample or a single annotated SVG elevation.

SVG is a data format here. Only a viewBox and direct rect children with data-type are
interpreted. Coordinates are in viewBox units (relative unless data-unit="m"). data-known
lists space-separated exhaustive classes. No transforms, styles, groups, DTD or external
resources. A rendered drawing, arbitrary SVG and raster images require prior annotation.
"""

import json
import math
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml.ElementTree import fromstring
from shapely import Polygon, box, union_all
from shapely.errors import GEOSException

from .core import Element, House, Opening, Task, Wall, Zone
from .geometry import _slope_shape
from .relations import EPS


def _object(source):
    if isinstance(source, str | Path):
        source = json.loads(Path(source).read_text(encoding="utf-8-sig"))
    if not isinstance(source, dict):
        raise ValueError("Ожидался JSON-объект")
    return source


def _numbered(items, prefix):
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise ValueError("Ожидался список объектов")
    used = {item["id"] for item in items if "id" in item}
    i = 0
    for item in items:
        if "id" not in item:
            while f"{prefix}{i}" in used:
                i += 1
            item = dict(item, id=f"{prefix}{i}")
            i += 1
        yield item


def _neutral(raw):
    if "walls" not in raw:
        unit = raw.get("unit", "m")
        raw = dict(unit=unit, walls=[{k: v for k, v in raw.items() if k != "unit"}])
    walls = []
    for wall in _numbered(raw["walls"], ""):
        if wall.get("elements") is not None:
            wall = dict(wall, elements=list(_numbered(wall["elements"], "e")))
        walls.append(wall)
    return House.model_validate(dict(raw, walls=walls))


def load(source: House | dict | str | Path) -> House:
    """Load a house or wall dictionary, JSON file or annotated .svg file."""
    if isinstance(source, House):
        return source
    try:
        if isinstance(source, str | Path) and Path(source).suffix.lower() == ".svg":
            return _svg(Path(source))
        raw = _object(source)
        if "sheet" in raw or "facades" in raw:
            return _native(raw.get("sheet", raw), raw.get("id", "house"))
        return _neutral(raw)
    except (AttributeError, IndexError, KeyError, TypeError, ParseError, GEOSException) as exc:
        raise ValueError(f"Некорректный фасад: {exc}") from exc


def _attrs(node, name, allowed):
    if node.tag not in (name, f"{{http://www.w3.org/2000/svg}}{name}"):
        raise ValueError(f"Ожидался SVG {name}")
    if extra := node.attrib.keys() - set(allowed.split()):
        raise ValueError(f"Неподдерживаемые атрибуты SVG: {sorted(extra)}")
    if (node.text or "").strip() or (node.tail or "").strip():
        raise ValueError("Текст внутри SVG не поддерживается")
    return node.attrib


def _rect(node, left, top):
    if len(node):
        raise ValueError("Вложенный SVG не поддерживается")
    attr = _attrs(node, "rect", "id x y width height data-type data-floor data-parent "
                  "data-material data-variant fill")
    height = float(attr["height"])
    return dict({k: attr[k] for k in ("id",) if k in attr}, type=attr["data-type"],
                x=float(attr.get("x", 0)) - left, y=top - float(attr.get("y", 0)) - height,
                width=float(attr["width"]), height=height, floor=attr.get("data-floor"),
                parent=attr.get("data-parent"), material=attr.get("data-material"),
                variant=attr.get("data-variant"), color=attr.get("fill"))


def _svg(path):
    root = fromstring(path.read_bytes(), forbid_dtd=True)
    attr = _attrs(root, "svg", "id viewBox data-unit data-known")
    left, bottom, width, height = map(float, attr["viewBox"].replace(",", " ").split())
    if not all(map(math.isfinite, (left, bottom))):
        raise ValueError("Некорректный viewBox")
    return _neutral(dict(id=attr.get("id", "0"), width=width, height=height,
                         unit=attr.get("data-unit", "relative"),
                         known=attr.get("data-known", "").split(),
                         elements=[_rect(node, left, bottom + height) for node in root]))


def _closed(faces):
    if len(faces) < 3 or not all(f["side"].get("orientation") for f in faces):
        return False
    x = y = 0
    for f in faces:
        nx, ny = f["side"]["orientation"]
        length = f["side"]["length_m"]
        x, y = x + ny * length, y - nx * length
    return math.hypot(x, y) <= len(faces) * 1e-6


def _triangle(left, right, eaves, pitch):
    peak = eaves + (right - left) * math.tan(math.radians(pitch)) / 2
    return Polygon([(left, eaves), (right, eaves), ((left + right) / 2, peak)])


def _simple_profiles(sheet):
    """Extra silhouette of a rectangular gable or shed roof, in each wall's local frame."""
    roof = sheet["spec"]["roof"]
    sides = [face["side"] for face in sheet["facades"]]
    if len(sides) != 4 or sheet.get("wings") or not _closed(sheet["facades"]):
        return {}
    if roof["kind"] not in {"gable", "shed"} or not roof.get("pitch_deg"):
        return {}
    first = 0 if sides[0]["length_m"] >= sides[1]["length_m"] - 1e-6 else 1
    down = next((i for i in [first, first + 2] if sides[i].get("has_entrance")), first)
    if direction := roof.get("down_to"):
        axis = "xy".index(direction[-1])
        sign = 1 if direction[0] == "+" else -1
        down = max(range(4), key=lambda k: sign * sides[k]["orientation"][axis])
    eaves = sheet["spec"]["eaves_m"]
    profiles = {s["index"]: [] for s in sides}
    high = eaves + sides[(down + 1) % 4]["length_m"] * math.tan(math.radians(roof["pitch_deg"]))
    for step in (1, 3):
        side = sides[(down + step) % 4]
        width = side["length_m"]
        cap = _triangle(0, width, eaves, roof["pitch_deg"])
        if roof["kind"] == "shed":
            cap = Polygon([(0, eaves), (width, eaves), (0 if step == 1 else width, high)])
        profiles[side["index"]].append(cap)
    if roof["kind"] == "shed":
        back = sides[(down + 2) % 4]
        profiles[back["index"]].append(box(0, eaves, back["length_m"], high))
    return profiles


def _wing_profiles(face, sheet):
    """Clip the projected wing gable to its run. Intersections of roofs remain unknown."""
    if not sheet.get("wings") or not face.get("runs"):
        return
    x = y = 0
    for other in sheet["facades"]:
        side = other["side"]
        nx, ny = side["orientation"]
        x, y = x + ny * side["length_m"], y - nx * side["length_m"]
        if other is face:
            break
    for run in face["runs"]:
        part = run["part"]
        roof = sheet["roofs"][part] if sheet.get("roofs") else sheet["spec"]["roof"]
        if roof["kind"] != "gable" or not roof.get("pitch_deg"):
            continue
        wing = sheet["wings"][part]
        dx, dy = wing["x1_m"] - wing["x0_m"], wing["y1_m"] - wing["y0_m"]
        across_x = (roof.get("down_to") or ("+y" if dx >= dy else "+x"))[-1] == "x"
        if across_x != (abs(ny) > 0.99):
            continue
        limits = [(x - wing[f"x{i}_m"]) * ny + (wing[f"y{i}_m"] - y) * nx for i in (0, 1)]
        cap = _triangle(min(limits), max(limits), run["eaves_m"], roof["pitch_deg"])
        yield cap.intersection(box(run["x0_m"], 0, run["x1_m"], cap.bounds[3]))


def _outline(face, sheet, profiles):
    side = face["side"]
    width = side["length_m"]
    eaves = sheet["spec"]["eaves_m"]
    base = face.get("silhouette") or [(0, 0), (width, 0), (width, eaves), (0, eaves)]
    caps = [_triangle(g["x0_m"], g["x1_m"], eaves, g["pitch_deg"])
            for g in sheet.get("wall_gables", []) if g["side"] == side["index"]]
    caps.extend(profiles.get(side["index"], []))
    caps.extend(_wing_profiles(face, sheet))
    simple = not any((sheet.get("wings"), sheet.get("wall_gables"), face.get("runs")))
    complete = simple and (
        side["index"] in profiles or sheet["spec"]["roof"]["kind"] in {"flat", "hip"})
    if not caps:
        return base, complete
    outline = union_all([Polygon(base), *caps])
    if not isinstance(outline, Polygon):
        return base, False
    return list(outline.exterior.coords)[:-1], complete


def _native_outline(raw, wall_polygon, width, eaves):
    variant = (raw.get("variant") or {}).get("kind")
    if (
        not wall_polygon.is_valid
        or raw["cls"] != "window"
        or variant != "slope"
    ):
        return None
    x, y, w, h = raw["x_m"], raw["y_m"], raw["w_m"], raw["h_m"]
    if x < -EPS or x + w > width + EPS or y < -EPS:
        return None
    frame = box(x, y, x + w, y + h)
    cut = _slope_shape(frame, wall_polygon, eaves)
    return None if cut.equals(frame) else list(cut.exterior.coords)[:-1]


def _element(raw, spec, materials, outline=None):
    kind, ref = raw["cls"], raw.get("material")
    mat = materials.get(ref, {})
    color = mat.get("color")
    if kind in {"door", "blind"} and not (ref or "").startswith("detail_"):
        direct = spec.get("door_color") if kind == "door" else None
        color = direct or spec.get("accent_trim") or color
    return Element(id=raw["id"], type=kind, x=raw["x_m"], y=raw["y_m"], width=raw["w_m"],
                   height=raw["h_m"], floor=raw.get("floor"), parent=raw.get("parent"),
                   material=mat.get("kind", ref), color=color,
                   variant=(raw.get("variant") or {}).get("kind"), outline=outline)


def _zone(raw, materials):
    ref = raw["material"]
    mat = materials.get(ref, {})
    return Zone(role=raw["role"], material=mat.get("kind", ref), color=mat.get("color"),
                polygon=raw["shape"])


def _wall(face, sheet, materials, profiles):
    side, spec = face["side"], sheet["spec"]
    elements = face.get("elements")
    zones = face.get("zones")
    outline, complete = _outline(face, sheet, profiles)
    wall_polygon = Polygon(outline)
    width, eaves = side["length_m"], spec["eaves_m"]
    return Wall(id=str(side["index"]), width=width, height=eaves,
                role="front" if side.get("has_entrance") else None,
                outline=outline, outline_complete=complete,
                elements=None if elements is None else [
                    _element(e, spec, materials, _native_outline(e, wall_polygon, width, eaves))
                    for e in elements],
                zones=None if zones is None else [_zone(z, materials) for z in zones])


def _native(sheet, name):
    spec = sheet["spec"]
    materials = {m["id"]: m for m in spec.get("materials", [])}
    roof = spec["roof"]
    ref = roof.get("material")
    cover = materials.get(ref, {})
    profiles = _simple_profiles(sheet)
    return House(id=name, floors=spec.get("floors"), roof=roof["kind"],
                 roof_material=cover.get("kind", ref), roof_color=cover.get("color"),
                 pitch=roof.get("pitch_deg"), style=spec.get("style") or None,
                 plinth=spec.get("plinth_m"), decor=spec.get("wall_decor"),
                 palette={k: m["color"] for k, m in materials.items() if m.get("color")},
                 closed=_closed(sheet["facades"]),
                 walls=[_wall(f, sheet, materials, profiles) for f in sheet["facades"]])


def _opening(wall, raw, runs):
    left = raw["x_m"]
    right = left + raw["width_m"]
    if runs:
        home = max(runs, key=lambda r: min(right, r["x1_m"]) - max(left, r["x0_m"]))
        left, right = max(left, home["x0_m"]), min(right, home["x1_m"])
    kind = {"door": "door_or_garage", "entrance": "door"}.get(raw["kind"], raw["kind"])
    return Opening(wall=wall, type=kind, x=left, width=right - left if runs else raw["width_m"])


def task_from_sheet(source: dict | str | Path, *, mode: str = "with_openings") -> Task:
    """Use a trusted input sheet only. Never read predicted or reference elements."""
    if mode not in ("blind", "with_openings"):
        raise ValueError("Режим должен быть blind или with_openings")
    raw = _object(source)
    try:
        sheet = raw.get("sheet", raw)
        spec = sheet["spec"]
        sides, openings = [], []
        for face in sheet["facades"]:
            side = face["side"]
            wall = str(side["index"])
            sides.append(wall)
            openings.extend(_opening(wall, o, face.get("runs")) for o in side.get("openings", [])
                            if mode == "with_openings" or o["kind"] in {"door", "entrance"})
        return Task(sides=sides, openings=openings, floors=spec["floors"],
                    roof=spec["roof"]["kind"], plinth=spec["plinth_m"] > 0)
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError(f"Некорректное задание: {exc}") from exc

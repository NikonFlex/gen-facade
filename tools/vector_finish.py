"""Внешний исследовательский инструмент над готовым листом SVG (gf#686).

Две операции без изменения генератора и формата листа:
- сетка филёнок внутри глухого полотна двери (по адресу стороны и `data-id`);
- сотовый SVG-паттерн для выбранной зоны отделки (по стороне, роли и индексу).
Отчёт содержит численные датчики неизменности, измеренные по исходному и новому SVG.
"""

import json
import math
import re
import sys
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree

from genfacade.render import sheet_format
from genfacade.render.parse import parse_sheet_svg
from genfacade.schema import EPS, ElementClass, ZoneRole

NS = f"{{{sheet_format.SVG_NS}}}"
TAG = {
    "defs": f"{NS}defs", "g": f"{NS}g", "line": f"{NS}line", "pattern": f"{NS}pattern",
    "polygon": f"{NS}polygon", "polyline": f"{NS}polyline", "rect": f"{NS}rect",
    "style": f"{NS}style",
}
OPTION_TYPES = {
    "--door-side": int, "--door-rows": int, "--door-cols": int,
    "--zone-side": int, "--zone-index": int,
    "--door-inset-m": float, "--door-gap-m": float,
    "--hex-edge-m": float, "--hex-seam-m": float,
    "--hex-phase-x-m": float, "--hex-phase-y-m": float, "--hex-angle-deg": float,
}
STRING_OPTIONS = frozenset({
    "--input", "--output", "--report", "--door-id", "--zone-role", "--hex-color",
})
DOOR_REQUIRED = frozenset({
    "--door-side", "--door-id", "--door-rows", "--door-cols",
    "--door-inset-m", "--door-gap-m",
})
HEX_REQUIRED = frozenset({
    "--zone-side", "--zone-role", "--hex-edge-m", "--hex-seam-m", "--hex-color",
})
HEX_OPTIONAL = frozenset({"--zone-index", "--hex-phase-x-m", "--hex-phase-y-m", "--hex-angle-deg"})
DEFAULT_PHASE = (0.0, 0.0, 0.0)
COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")
TRANSFORM_RE = re.compile(
    r"translate\(([^)]+)\)\s*rotate\(([^)]+)\)")
HEX_CLIP_EPS = 0.0


class Refusal(Exception):
    """Явный отказ инструмента: причина пишется в stderr, файлы не создаются."""


class DoorParams(NamedTuple):
    side: int
    ident: str
    rows: int
    cols: int
    inset: float
    gap: float


class HexParams(NamedTuple):
    side: int
    role: ZoneRole
    index: int | None
    edge: float
    seam: float
    color: str
    phase_x: float
    phase_y: float
    angle: float


def _convert(key: str, raw: str):
    if key in STRING_OPTIONS:
        return raw
    kind = OPTION_TYPES[key]
    try:
        value = kind(raw)
    except ValueError as exc:
        raise Refusal(f"нечисловое значение {key}: {raw}") from exc
    if kind is float and not math.isfinite(value):
        raise Refusal(f"нечисловое значение {key}: {raw}")
    return value


def _parse_argv(argv: list[str]) -> dict:
    known = STRING_OPTIONS | set(OPTION_TYPES)
    if len(argv) % 2:
        raise Refusal("неполная пара аргумент-значение")
    values = {}
    for key, raw in zip(argv[0::2], argv[1::2], strict=True):
        if key not in known:
            raise Refusal(f"неизвестный аргумент {key}")
        values[key] = _convert(key, raw)
    return values


def _same_path(left: Path, right: Path) -> bool:
    if left.exists() and right.exists():
        return left.samefile(right)
    return left.resolve() == right.resolve()


def _paths(values: dict) -> tuple[Path, Path, Path | None]:
    for key in ("--input", "--output"):
        if key not in values:
            raise Refusal(f"не задан {key}")
    source = Path(values["--input"])
    output = Path(values["--output"])
    report = Path(values["--report"]) if "--report" in values else None
    if _same_path(source, output):
        raise Refusal("--output совпадает с --input")
    if report is not None and _same_path(source, report):
        raise Refusal("--report совпадает с --input")
    if report is not None and _same_path(output, report):
        raise Refusal("--report совпадает с --output")
    for path in (output, report):
        if path is None:
            continue
        if not path.parent.is_dir():
            raise Refusal(f"нет папки для записи: {path.parent}")
        if path.exists() and not path.is_file():
            raise Refusal(f"ожидался путь файла: {path}")
    return source, output, report


def _door_params(values: dict) -> DoorParams | None:
    if not any(key in values for key in DOOR_REQUIRED):
        return None
    missing = sorted(DOOR_REQUIRED - values.keys())
    if missing:
        raise Refusal(f"неполный адрес двери: нет {', '.join(missing)}")
    params = DoorParams(
        side=values["--door-side"], ident=values["--door-id"],
        rows=values["--door-rows"], cols=values["--door-cols"],
        inset=values["--door-inset-m"], gap=values["--door-gap-m"])
    _validate_door_params(params)
    return params


def _validate_door_params(params: DoorParams) -> None:
    if params.rows < 1 or params.cols < 1:
        raise Refusal("ряды и колонки филёнок должны быть не меньше 1")
    if not (params.inset > 0 and math.isfinite(params.inset)):
        raise Refusal("отступ филёнок должен быть положительным")
    if not (params.gap >= 0 and math.isfinite(params.gap)):
        raise Refusal("зазор филёнок должен быть неотрицательным")


def _hex_option(values: dict, key: str, default: float) -> float:
    return values[key] if key in values else default


def _hex_params(values: dict) -> HexParams | None:
    if not any(key in values for key in HEX_REQUIRED | HEX_OPTIONAL):
        return None
    missing = sorted(HEX_REQUIRED - values.keys())
    if missing:
        raise Refusal(f"неполный адрес зоны/узора: нет {', '.join(missing)}")
    try:
        role = ZoneRole(values["--zone-role"])
    except ValueError as exc:
        raise Refusal(f"неизвестная роль зоны: {values['--zone-role']}") from exc
    index = values["--zone-index"] if "--zone-index" in values else None
    params = HexParams(
        side=values["--zone-side"], role=role, index=index,
        edge=values["--hex-edge-m"], seam=values["--hex-seam-m"], color=values["--hex-color"],
        phase_x=_hex_option(values, "--hex-phase-x-m", DEFAULT_PHASE[0]),
        phase_y=_hex_option(values, "--hex-phase-y-m", DEFAULT_PHASE[1]),
        angle=_hex_option(values, "--hex-angle-deg", DEFAULT_PHASE[2]))
    _validate_hex_params(params)
    return params


def _validate_hex_params(params: HexParams) -> None:
    if not (params.edge > 0 and math.isfinite(params.edge)):
        raise Refusal("ребро шестиугольника должно быть положительным")
    if not (params.seam > 0 and math.isfinite(params.seam)):
        raise Refusal("шов шестиугольника должен быть положительным")
    if params.seam >= params.edge * math.sqrt(3):
        raise Refusal("шов не меньше ширины ячейки (ребро * sqrt(3))")
    if not math.isfinite(3 * params.edge):
        raise Refusal("период узора вне числового диапазона")
    if not COLOR_RE.fullmatch(params.color):
        raise Refusal(f"цвет должен быть #rrggbb: {params.color}")
    if params.index is not None and params.index < 0:
        raise Refusal("индекс зоны не может быть отрицательным")


def _read_sheet(source: Path) -> tuple[bytes, str, ElementTree.Element, dict]:
    try:
        raw = source.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise Refusal(f"не читается входной SVG: {exc}") from exc
    try:
        root = ElementTree.fromstring(text)  # noqa: S314 — свой лист SVG, как в render/parse.py
        parsed = parse_sheet_svg(text, unique_sides=True)
    except (ElementTree.ParseError, ValueError, KeyError) as exc:
        raise Refusal(f"нечитаемый лист SVG: {exc}") from exc
    if not parsed:
        raise Refusal("в SVG нет ни одной стороны фасада")
    return raw, text, root, parsed


def _facade_group(root: ElementTree.Element, side: int) -> ElementTree.Element:
    path = f".//{TAG['g']}[@class='{sheet_format.FACADE_CLASS}'][@{sheet_format.SIDE}='{side}']"
    group = root.find(path)
    if group is None:
        raise Refusal(f"на листе нет стороны {side}")
    return group


def _zone_polygons(group: ElementTree.Element, role: ZoneRole) -> list[ElementTree.Element]:
    return [p for p in group.findall(TAG["polygon"])
            if p.get(sheet_format.ROLE) == role.value]


def _select_polygon(polygons: list[ElementTree.Element], index: int | None
                    ) -> ElementTree.Element:
    if not polygons:
        raise Refusal("выбранная зона не найдена")
    if index is None:
        if len(polygons) != 1:
            raise Refusal("несколько зон роли: задайте --zone-index")
        return polygons[0]
    if index >= len(polygons):
        raise Refusal(f"зона с индексом {index} не найдена")
    return polygons[index]


def _polygon_points_text(points: list[tuple[float, float]]) -> str:
    return " ".join(f"{sheet_format.num(x)},{sheet_format.num(y)}" for x, y in points)


def _hex_vertices(cx: float, cy: float, radius: float) -> list[tuple[float, float]]:
    return [
        (cx + radius * math.cos(math.pi * k / 3),
         cy + radius * math.sin(math.pi * k / 3))
        for k in range(6)
    ]


def _hex_overlaps(cx: float, cy: float, radius: float, tile_w: float, tile_h: float) -> bool:
    half_h = radius * math.sqrt(3) / 2
    x_overlap = max(cx - radius, 0.0) < min(cx + radius, tile_w) - HEX_CLIP_EPS
    y_overlap = max(cy - half_h, 0.0) < min(cy + half_h, tile_h) - HEX_CLIP_EPS
    return x_overlap and y_overlap


def _hex_polygons(edge: float, seam: float
                  ) -> tuple[list[list[tuple[float, float]]], float, float]:
    radius = edge - seam / math.sqrt(3)
    tile_w = 3 * edge
    tile_h = math.sqrt(3) * edge
    centers = [(0.0, 0.0), (tile_w / 2, tile_h / 2)]
    polygons: list[list[tuple[float, float]]] = []
    for base_x, base_y in centers:
        for i in range(-1, 3):
            for j in range(-1, 3):
                cx, cy = base_x + i * tile_w, base_y + j * tile_h
                if _hex_overlaps(cx, cy, radius, tile_w, tile_h):
                    polygons.append(_hex_vertices(cx, cy, radius))
    return polygons, tile_w, tile_h


def _unique_id(root: ElementTree.Element, base: str) -> str:
    ids = {node.get("id") for node in root.iter() if node.get("id") is not None}
    if base not in ids:
        return base
    suffix = 2
    while f"{base}-{suffix}" in ids:
        suffix += 1
    return f"{base}-{suffix}"


def _hex_pattern(ident: str, params: HexParams, polygons: list[list[tuple[float, float]]],
                 tile: tuple[float, float]) -> ElementTree.Element:
    tile_w, tile_h = tile
    transform = (f"translate({sheet_format.num(params.phase_x)},{sheet_format.num(params.phase_y)})"
                 f" rotate({sheet_format.num(params.angle)})")
    pattern = ElementTree.Element(TAG["pattern"], {
        "id": ident, "patternUnits": "userSpaceOnUse",
        "width": sheet_format.num(tile_w), "height": sheet_format.num(tile_h),
        "patternTransform": transform,
    })
    for points in polygons:
        ElementTree.SubElement(pattern, TAG["polygon"], {
            "points": _polygon_points_text(points), "fill": params.color,
        })
    return pattern


def _add_pattern(root: ElementTree.Element, pattern: ElementTree.Element) -> None:
    defs = root.find(TAG["defs"])
    if defs is None:
        defs = ElementTree.Element(TAG["defs"])
        style = root.find(TAG["style"])
        index = list(root).index(style) + 1 if style is not None else 0
        root.insert(index, defs)
    defs.append(pattern)


def _apply_hex(root: ElementTree.Element, params: HexParams) -> None:
    group = _facade_group(root, params.side)
    selected = _select_polygon(_zone_polygons(group, params.role), params.index)
    polygons, tile_w, tile_h = _hex_polygons(params.edge, params.seam)
    ident = _unique_id(root, f"hex-{params.side}-{params.role.value}")
    _add_pattern(root, _hex_pattern(ident, params, polygons, (tile_w, tile_h)))
    selected.set("fill", f"url(#{ident})")


def _find_door(group: ElementTree.Element, ident: str) -> ElementTree.Element:
    found = [r for r in group.findall(TAG["rect"]) if r.get(sheet_format.ID) == ident]
    if not found:
        raise Refusal(f"дверь {ident} не найдена")
    if len(found) != 1:
        raise Refusal(f"дверь {ident} задана неоднозначно")
    door = found[0]
    if door.get(sheet_format.CLS) != ElementClass.DOOR:
        raise Refusal(f"элемент {ident} не дверь")
    if door.get(sheet_format.VARIANT) is not None:
        raise Refusal(f"дверь {ident} не глухая: задан data-variant")
    return door


def _float_attr(node: ElementTree.Element, key: str) -> float:
    try:
        return float(node.get(key))
    except (TypeError, ValueError) as exc:
        raise Refusal(f"у двери нет числового {key}") from exc


def _door_box(door: ElementTree.Element) -> tuple[float, float, float, float]:
    return (
        _float_attr(door, "x"), _float_attr(door, "y"),
        _float_attr(door, "width"), _float_attr(door, "height"),
    )


def _panel_size(box: tuple[float, float, float, float], params: DoorParams
                ) -> tuple[float, float]:
    _, _, width, height = box
    pw = (width - 2 * params.inset - (params.cols - 1) * params.gap) / params.cols
    ph = (height - 2 * params.inset - (params.rows - 1) * params.gap) / params.rows
    if not (pw > 0 and ph > 0 and math.isfinite(pw) and math.isfinite(ph)):
        raise Refusal("размер филёнки не положителен")
    return pw, ph


def _point_inside(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
    dx, dy, dw, dh = box
    return dx - EPS <= x <= dx + dw + EPS and dy - EPS <= y <= dy + dh + EPS


def _node_inside(node: ElementTree.Element, box: tuple[float, float, float, float]) -> bool:
    if node.tag == TAG["rect"]:
        x, y = _float_attr(node, "x"), _float_attr(node, "y")
        return _point_inside(x, y, box) and _point_inside(
            x + _float_attr(node, "width"), y + _float_attr(node, "height"), box)
    if node.tag == TAG["line"]:
        return _point_inside(_float_attr(node, "x1"), _float_attr(node, "y1"), box) and (
            _point_inside(_float_attr(node, "x2"), _float_attr(node, "y2"), box))
    if node.tag == TAG["polyline"]:
        pairs = (node.get("points") or "").split()
        return bool(pairs) and all(
            _point_inside(float(x), float(y), box)
            for x, y in (pair.split(",") for pair in pairs)
        )
    return False


def _remove_door_trim(group: ElementTree.Element, box: tuple[float, float, float, float]
                      ) -> None:
    for node in list(group):
        if node.get("class") == "trim-line" and _node_inside(node, box):
            group.remove(node)


def _panel_boxes(box: tuple[float, float, float, float], params: DoorParams,
                 size: tuple[float, float]) -> list[tuple[float, float, float, float]]:
    dx, dy, _, _ = box
    pw, ph = size
    return [
        (dx + params.inset + col * (pw + params.gap),
         dy + params.inset + row * (ph + params.gap), pw, ph)
        for row in range(params.rows) for col in range(params.cols)
    ]


def _insert_panels(group: ElementTree.Element, door: ElementTree.Element,
                   boxes: list[tuple[float, float, float, float]]) -> None:
    index = list(group).index(door) + 1
    for x, y, width, height in boxes:
        node = ElementTree.Element(TAG["rect"], {
            "class": "trim-line", "x": sheet_format.num(x), "y": sheet_format.num(y),
            "width": sheet_format.num(width), "height": sheet_format.num(height),
            "fill": "none",
        })
        group.insert(index, node)
        index += 1


def _apply_door(root: ElementTree.Element, params: DoorParams) -> None:
    group = _facade_group(root, params.side)
    door = _find_door(group, params.ident)
    box = _door_box(door)
    size = _panel_size(box, params)
    _remove_door_trim(group, box)
    _insert_panels(group, door, _panel_boxes(box, params, size))


def _side_signatures(root: ElementTree.Element) -> dict[int, str]:
    result = {}
    for group in root.iter(TAG["g"]):
        if (group.get("class") == sheet_format.FACADE_CLASS
                and group.get(sheet_format.SIDE) is not None):
            xml = ElementTree.tostring(group, encoding="unicode")
            result[int(group.get(sheet_format.SIDE))] = ElementTree.canonicalize(
                xml_data=xml, strip_text=True)
    return result


def _count_changed_sides(before: dict[int, str], after: dict[int, str],
                         targets: set[int]) -> int:
    changed = 0
    for side in set(before) | set(after):
        if side in targets:
            continue
        old = before[side] if side in before else None
        new = after[side] if side in after else None
        if old != new:
            changed += 1
    return changed


def _list_diffs(left: list, right: list) -> int:
    return abs(len(left) - len(right)) + sum(
        1 for a, b in zip(left, right, strict=False) if a != b)


def _parsed_diffs(before: dict, after: dict) -> int:
    total = 0
    for side in set(before) | set(after):
        old = before[side] if side in before else ([], [])
        new = after[side] if side in after else ([], [])
        total += _list_diffs(old[0], new[0]) + _list_diffs(old[1], new[1])
    return total


def _pattern_geometry(pattern: ElementTree.Element) -> dict:
    tile_w = float(pattern.get("width"))
    tile_h = float(pattern.get("height"))
    polygons = list(pattern.iter(TAG["polygon"]))
    first_points = [
        tuple(map(float, pair.split(",")))
        for pair in (polygons[0].get("points") or "").split()
    ]
    cx = sum(x for x, _ in first_points) / len(first_points)
    cy = sum(y for _, y in first_points) / len(first_points)
    radius = math.hypot(first_points[0][0] - cx, first_points[0][1] - cy)
    edge = tile_w / 3
    seam = (edge - radius) * math.sqrt(3)
    match = TRANSFORM_RE.search(pattern.get("patternTransform") or "")
    if match is None:
        raise Refusal("у паттерна нет patternTransform")
    tx, ty = re.split(r"[,\s]+", match.group(1).strip())
    angle = float(match.group(2).split()[0].rstrip(","))
    return {
        "edge_m": edge, "painted_edge_m": radius, "seam_m": seam,
        "tile_w_m": tile_w, "tile_h_m": tile_h,
        "phase_x_m": float(tx), "phase_y_m": float(ty), "angle_deg": angle,
        "closed_shapes_count": len(polygons),
        "color": polygons[0].get("fill"),
    }


def _measure_hex(root: ElementTree.Element, params: HexParams) -> dict:
    group = _facade_group(root, params.side)
    selected = _select_polygon(_zone_polygons(group, params.role), params.index)
    match = re.fullmatch(r"url\(#([^)]+)\)", selected.get("fill") or "")
    if match is None:
        raise Refusal("выбранная зона не залита паттерном")
    ident = match.group(1)
    for node in root.iter():
        if node.get("id") == ident and node.tag == TAG["pattern"]:
            return _pattern_geometry(node)
    raise Refusal(f"паттерн {ident} не найден в defs")


def _door_glass_count(group: ElementTree.Element, box: tuple[float, float, float, float]
                      ) -> int:
    count = 0
    for node in group.iter(TAG["rect"]):
        if node.get("class") == "door-glass" and _node_inside(node, box):
            count += 1
    return count


def _measure_door(root: ElementTree.Element, parsed: dict, params: DoorParams) -> dict:
    group = _facade_group(root, params.side)
    door = _find_door(group, params.ident)
    box = _door_box(door)
    panels = [
        node for node in group.iter(TAG["rect"])
        if node.get("class") == "trim-line"
        and node.get(sheet_format.CLS) is None
        and _node_inside(node, box)
    ]
    elements, _ = parsed[params.side]
    parsed_door = next(e for e in elements if e.id == params.ident)
    variant = (None if parsed_door.variant is None
               else sheet_format.encode_variant(parsed_door.variant))
    return {
        "panels_count": len(panels),
        "panel_w_m": _float_attr(panels[0], "width"),
        "panel_h_m": _float_attr(panels[0], "height"),
        "door_glass_count": _door_glass_count(group, box),
        "door_variant": variant,
    }


def _serialize(root: ElementTree.Element) -> str:
    ElementTree.register_namespace("", sheet_format.SVG_NS)
    ElementTree.indent(root)
    return ElementTree.tostring(root, encoding="unicode")


def _base_report(original_root: ElementTree.Element, output_root: ElementTree.Element,
                 parsed: tuple[dict, dict], targets: set[int]) -> dict:
    before_parsed, after_parsed = parsed
    return {
        "changed_layout_objects": _parsed_diffs(before_parsed, after_parsed),
        "changed_other_sides": _count_changed_sides(
            _side_signatures(original_root), _side_signatures(output_root), targets),
        "svg_roundtrip_ok": after_parsed == before_parsed,
    }


def _run(argv: list[str]) -> None:
    values = _parse_argv(argv)
    source, output, report_path = _paths(values)
    door_params = _door_params(values)
    hex_params = _hex_params(values)
    if door_params is None and hex_params is None:
        raise Refusal("не задано ни одной операции")
    raw, text, root, before_parsed = _read_sheet(source)
    original_root = ElementTree.fromstring(text)  # noqa: S314 — тот же свой лист SVG
    if door_params is not None:
        _apply_door(root, door_params)
    if hex_params is not None:
        _apply_hex(root, hex_params)
    output_text = _serialize(root)
    output_root = ElementTree.fromstring(output_text)  # noqa: S314 — вывод этого же модуля
    after_parsed = parse_sheet_svg(output_text, unique_sides=True)
    targets = {p.side for p in (door_params, hex_params) if p is not None}
    report = _base_report(original_root, output_root, (before_parsed, after_parsed), targets)
    if door_params is not None:
        report.update(_measure_door(output_root, after_parsed, door_params))
    if hex_params is not None:
        report.update(_measure_hex(output_root, hex_params))
    output.write_text(output_text, encoding="utf-8")
    report["source_unchanged"] = source.read_bytes() == raw
    if report_path is not None:
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    try:
        _run(sys.argv[1:] if argv is None else argv)
    except (Refusal, OSError) as exc:
        print(f"отказ: {exc}", file=sys.stderr)
        return 1
    else:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())

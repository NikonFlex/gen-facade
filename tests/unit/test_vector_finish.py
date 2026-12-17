"""Исследовательский инструмент над готовым SVG листа (gf#686): сетка филёнок глухой двери и
сотовый узор выбранной зоны отделки."""

import io
import json
import math
import re
import runpy
import sys
from contextlib import redirect_stderr
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree

import pytest

from genfacade.render import sheet_format
from genfacade.render.parse import parse_sheet_svg
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    ElementClass,
    MaterialZone,
    OpeningVariant,
    VariantKind,
    ZoneRole,
)

NS = "{http://www.w3.org/2000/svg}"
EPS = 1e-6
EDGE = 0.18
SEAM = 0.012
COLOR = "#c8a882"

DOOR_FLAGS = {
    "--door-side": 0,
    "--door-id": "d1",
    "--door-rows": 3,
    "--door-cols": 2,
    "--door-inset-m": 0.09,
    "--door-gap-m": 0.06,
}
HEX_FLAGS = {
    "--zone-side": 0,
    "--zone-role": "main",
    "--hex-edge-m": EDGE,
    "--hex-seam-m": SEAM,
    "--hex-color": COLOR,
}
PHASE_FLAGS = {
    "--hex-phase-x-m": 0.05,
    "--hex-phase-y-m": 0.03,
    "--hex-angle-deg": 30,
}
COMMON_KEYS = {
    "changed_layout_objects",
    "changed_other_sides",
    "source_unchanged",
    "svg_roundtrip_ok",
}
DOOR_KEYS = {
    "panels_count",
    "panel_w_m",
    "panel_h_m",
    "door_glass_count",
    "door_variant",
}
HEX_KEYS = {
    "edge_m",
    "seam_m",
    "tile_w_m",
    "tile_h_m",
    "phase_x_m",
    "phase_y_m",
    "angle_deg",
    "closed_shapes_count",
    "color",
}


class CliResult(NamedTuple):
    code: int
    stderr: str
    input_path: Path
    output_path: Path
    report_path: Path
    before: bytes

    @property
    def report(self) -> dict:
        assert self.report_path.exists(), self.report_path
        return json.loads(self.report_path.read_text(encoding="utf-8"))


def run_cli(tmp_path: Path, svg_text: str, args: list[str],
            names: tuple[str, str] = ("out.svg", "report.json")) -> CliResult:
    """Запуск CLI в процессе: модуль импортируется здесь, а не при сборе тестов."""
    from tools.vector_finish import main

    input_path = tmp_path / "sheet.svg"
    input_path.write_text(svg_text, encoding="utf-8")
    before = input_path.read_bytes()
    output_path = tmp_path / names[0]
    report_path = tmp_path / names[1]
    argv = [
        "--input", str(input_path),
        "--output", str(output_path),
        "--report", str(report_path),
        *args,
    ]
    stderr = io.StringIO()
    with redirect_stderr(stderr):
        code = main(argv)
    return CliResult(code, stderr.getvalue(), input_path, output_path, report_path, before)


def flags(values: dict[str, object]) -> list[str]:
    return [str(item) for pair in values.items() for item in pair]


@pytest.fixture
def svg_variants(lay_out, cfg) -> dict[str, str]:
    """Настоящие листы sheet_svg: базовый, с глухой d1 и остеклённой d2, с двумя зонами main."""
    sheet = lay_out()
    front = sheet.facades[0]
    door = next(e for e in front.elements if e.cls is ElementClass.DOOR)
    d2 = door.model_copy(update={
        "id": "d2",
        "x_m": door.x_m - 1.3,
        "variant": OpeningVariant(kind=VariantKind.GLAZED, cols=1, rows=2),
    })
    doors = sheet.model_copy(update={"facades": [
        front.model_copy(update={"elements": [*front.elements, d2]}),
        *sheet.facades[1:],
    ]})
    main = next(z for z in front.zones if z.role is ZoneRole.MAIN)
    twin = MaterialZone(shape=[(0.0, 0.5), (5.0, 0.5), (5.0, 3.25), (0.0, 3.25)],
                        material=main.material, role=ZoneRole.MAIN)
    ambiguous = sheet.model_copy(update={"facades": [
        front.model_copy(update={"zones": [*front.zones, twin]}),
        *sheet.facades[1:],
    ]})
    return {
        "base": sheet_svg(sheet, cfg),
        "doors": sheet_svg(doors, cfg),
        "ambiguous": sheet_svg(ambiguous, cfg),
        "broken": "<svg",
        "foreign": '<svg xmlns="http://www.w3.org/2000/svg">'
                   '<rect width="1" height="1"/></svg>',
    }


def _facade(root: ElementTree.Element, side: int) -> ElementTree.Element:
    for group in root.iter(f"{NS}g"):
        if (group.get("class") == sheet_format.FACADE_CLASS
                and group.get(sheet_format.SIDE) == str(side)):
            return group
    raise AssertionError(f"нет группы стороны {side}")


def _canonical(node: ElementTree.Element) -> tuple:
    tag = node.tag.rsplit("}", 1)[-1]
    return (
        tag,
        tuple(sorted(node.attrib.items())),
        (node.text or "").strip(),
        tuple(_canonical(child) for child in node),
    )


def _zone_polygons(group: ElementTree.Element, role: str | None = None
                   ) -> list[ElementTree.Element]:
    return [
        p for p in group.findall(f"{NS}polygon")
        if p.get(sheet_format.ROLE) is not None
        and (role is None or p.get(sheet_format.ROLE) == role)
    ]


def _openings(group: ElementTree.Element) -> list[ElementTree.Element]:
    return [
        node for node in group.findall(f"{NS}rect")
        if node.get(sheet_format.CLS) in {ElementClass.WINDOW, ElementClass.DOOR}
    ]


def _assert_other_sides_unchanged(output: str, original: str, side: int) -> None:
    before = ElementTree.fromstring(original)
    after = ElementTree.fromstring(output)
    sides_before = {
        int(g.get(sheet_format.SIDE)): _canonical(g)
        for g in before.iter(f"{NS}g")
        if g.get("class") == sheet_format.FACADE_CLASS
    }
    sides_after = {
        int(g.get(sheet_format.SIDE)): _canonical(g)
        for g in after.iter(f"{NS}g")
        if g.get("class") == sheet_format.FACADE_CLASS
    }
    assert {k: v for k, v in sides_after.items() if k != side} == {
        k: v for k, v in sides_before.items() if k != side
    }


def assert_preserved(result: CliResult, original: str) -> dict:
    assert result.code == 0, result.stderr
    assert result.input_path.read_bytes() == result.before
    assert result.output_path.exists()
    report = result.report
    assert isinstance(report, dict)
    assert all(not isinstance(value, (dict, list)) for value in report.values())
    assert report["changed_layout_objects"] == 0
    assert report["changed_other_sides"] == 0
    assert report["source_unchanged"] is True
    assert report["svg_roundtrip_ok"] is True
    output = result.output_path.read_text(encoding="utf-8")
    assert parse_sheet_svg(output) == parse_sheet_svg(original)
    return report


def assert_refused(result: CliResult) -> None:
    assert result.code != 0
    assert result.stderr.strip(), "отказ без причины в stderr"
    assert result.input_path.read_bytes() == result.before
    for path in (result.output_path, result.report_path):
        if path.resolve() != result.input_path.resolve():
            assert not path.exists(), path


def _zone_polygon(group: ElementTree.Element, role: str, index: int = 0
                  ) -> ElementTree.Element:
    polygons = _zone_polygons(group, role)
    assert len(polygons) > index
    return polygons[index]


def _pattern_id(poly: ElementTree.Element) -> str:
    fill = poly.get("fill") or ""
    match = re.fullmatch(r"url\(#([^)]+)\)", fill)
    assert match, fill
    return match.group(1)


def _defs_pattern(root: ElementTree.Element, ident: str) -> ElementTree.Element:
    for defs in root.iter(f"{NS}defs"):
        for node in defs.iter():
            if node.get("id") == ident:
                assert node.tag == f"{NS}pattern"
                return node
    raise AssertionError(f"в <defs> нет pattern {ident}")


def _polygon_points(node: ElementTree.Element) -> list[tuple[float, float]]:
    points = [tuple(map(float, pair.split(","))) for pair in node.get("points").split()]
    if len(points) == 7 and math.dist(points[0], points[-1]) < EPS:
        points = points[:-1]
    return points


def _check_hex_polygon(points: list[tuple[float, float]], edge: float, seam: float
                       ) -> tuple[float, float]:
    assert len(points) == 6
    cx = sum(x for x, _ in points) / len(points)
    cy = sum(y for _, y in points) / len(points)
    radius = edge - seam / math.sqrt(3)
    assert all(math.hypot(x - cx, y - cy) == pytest.approx(radius, abs=EPS)
               for x, y in points)
    angles = sorted(math.atan2(y - cy, x - cx) for x, y in points)
    gaps = [angles[i + 1] - angles[i] for i in range(len(angles) - 1)]
    gaps.append(angles[0] + 2 * math.pi - angles[-1])
    assert all(gap == pytest.approx(math.pi / 3, abs=EPS) for gap in gaps)
    assert any((x - cx) == pytest.approx(radius, abs=EPS)
               and (y - cy) == pytest.approx(0.0, abs=EPS) for x, y in points)
    assert any((cx - x) == pytest.approx(radius, abs=EPS)
               and (y - cy) == pytest.approx(0.0, abs=EPS) for x, y in points)
    return cx, cy


def _toroidal(point: tuple[float, float], reference: tuple[float, float],
              tile_w: float, tile_h: float) -> tuple[float, float]:
    dx = abs(point[0] - reference[0]) % tile_w
    dy = abs(point[1] - reference[1]) % tile_h
    return min(dx, tile_w - dx), min(dy, tile_h - dy)


def _check_lattice(centers: list[tuple[float, float]], edge: float) -> None:
    tile_w, tile_h = 3 * edge, math.sqrt(3) * edge
    residues: list[tuple[float, float]] = []
    for cx, cy in centers:
        point = (cx % tile_w, cy % tile_h)
        if not any(_toroidal(point, old, tile_w, tile_h) == pytest.approx((0.0, 0.0),
                                                                          abs=EPS)
                   for old in residues):
            residues.append(point)
    assert len(residues) == 2
    dx, dy = _toroidal(residues[0], residues[1], tile_w, tile_h)
    assert math.hypot(dx, dy) == pytest.approx(math.sqrt(3) * edge, abs=EPS)


def _check_transform(transform: str | None, phase_x: float, phase_y: float,
                     angle: float) -> None:
    assert transform
    translate = re.search(r"translate\(([^)]+)\)", transform)
    rotate = re.search(r"rotate\(([^)]+)\)", transform)
    assert translate and rotate
    assert transform.index("translate") < transform.index("rotate")
    tx, ty = re.split(r"[,\s]+", translate.group(1).strip())
    assert float(tx) == pytest.approx(phase_x)
    assert float(ty) == pytest.approx(phase_y)
    assert float(rotate.group(1).split()[0].rstrip(",")) == pytest.approx(angle)


def check_pattern(pattern: ElementTree.Element, edge: float, seam: float, color: str,
                  report_count: int) -> None:
    assert pattern.get("patternUnits") == "userSpaceOnUse"
    assert float(pattern.get("width")) == pytest.approx(3 * edge)
    assert float(pattern.get("height")) == pytest.approx(math.sqrt(3) * edge)
    polygons = list(pattern.iter(f"{NS}polygon"))
    assert polygons
    assert len(polygons) == report_count
    centers = [
        _check_hex_polygon(_polygon_points(node), edge, seam)
        for node in polygons
    ]
    _check_lattice(centers, edge)
    assert all((node.get("fill") or "").lower() == color.lower() for node in polygons)


def _door_panels(root: ElementTree.Element, door: tuple[float, float, float, float]
                 ) -> list[tuple[float, float, float, float]]:
    dx, dy, dw, dh = door
    group = _facade(root, 0)
    panels = []
    for node in group.iter(f"{NS}rect"):
        if node.get("class") != "trim-line":
            continue
        assert node.get(sheet_format.CLS) is None
        x, y, w, h = (float(node.get(key)) for key in ("x", "y", "width", "height"))
        if (dx - EPS <= x and x + w <= dx + dw + EPS
                and dy - EPS <= y and y + h <= dy + dh + EPS):
            panels.append((x, y, w, h))
    return panels


def _assert_door_panels(root: ElementTree.Element, count: int, width: float,
                        height: float) -> None:
    parsed, _ = parse_sheet_svg(ElementTree.tostring(root, encoding="unicode"))[0]
    door = next(e for e in parsed if e.id == "d1")
    assert door.cls is ElementClass.DOOR
    assert door.variant is None
    panels = _door_panels(root, (door.x_m, door.y_m, door.w_m, door.h_m))
    assert len(panels) == count
    assert len({(round(x, 6), round(y, 6)) for x, y, _, _ in panels}) == count
    assert all(w == pytest.approx(width) for _, _, w, _ in panels)
    assert all(h == pytest.approx(height) for _, _, _, h in panels)


@pytest.mark.parametrize(("rows", "cols", "inset", "gap", "count", "width", "height"), [
    (3, 2, 0.09, 0.06, 6, 0.33, 0.60),
    (1, 3, 0.09, 0.03, 3, 0.22, 1.92),
])
def test_door_panel_grid(svg_variants, tmp_path, rows, cols, inset, gap,
                         count, width, height):
    original = svg_variants["base"]
    args = flags({
        **DOOR_FLAGS,
        "--door-rows": rows,
        "--door-cols": cols,
        "--door-inset-m": inset,
        "--door-gap-m": gap,
    })
    result = run_cli(tmp_path, original, args)
    report = assert_preserved(result, original)
    assert DOOR_KEYS <= report.keys()
    assert report["panels_count"] == count
    assert report["panel_w_m"] == pytest.approx(width)
    assert report["panel_h_m"] == pytest.approx(height)
    assert report["door_glass_count"] == 0
    assert report["door_variant"] is None
    output = result.output_path.read_text(encoding="utf-8")
    root = ElementTree.fromstring(output)
    _assert_door_panels(root, count, width, height)
    door_nodes = [n for n in root.iter(f"{NS}rect")
                  if n.get(sheet_format.ID) == "d1"]
    assert len(door_nodes) == 1
    assert door_nodes[0].get(sheet_format.VARIANT) is None
    assert not [n for n in root.iter() if n.get("class") == "door-glass"]
    _assert_other_sides_unchanged(output, original, 0)


def test_hex_pattern_geometry_and_isolated_zone(svg_variants, tmp_path):
    original = svg_variants["base"]
    args = flags({**HEX_FLAGS, **PHASE_FLAGS})
    result = run_cli(tmp_path, original, args)
    report = assert_preserved(result, original)
    assert HEX_KEYS <= report.keys()
    assert report["edge_m"] == pytest.approx(EDGE)
    assert report["painted_edge_m"] == pytest.approx(EDGE - SEAM / math.sqrt(3))
    assert report["seam_m"] == pytest.approx(SEAM)
    assert report["tile_w_m"] == pytest.approx(3 * EDGE)
    assert report["tile_h_m"] == pytest.approx(math.sqrt(3) * EDGE)
    assert report["phase_x_m"] == pytest.approx(0.05)
    assert report["phase_y_m"] == pytest.approx(0.03)
    assert report["angle_deg"] == pytest.approx(30.0)
    assert report["color"] == COLOR
    output = result.output_path.read_text(encoding="utf-8")
    before = ElementTree.fromstring(original)
    root = ElementTree.fromstring(output)
    side_before, side_after = _facade(before, 0), _facade(root, 0)
    selected_before = _zone_polygon(side_before, ZoneRole.MAIN)
    selected = _zone_polygon(side_after, ZoneRole.MAIN)
    ident = _pattern_id(selected)
    pattern = _defs_pattern(root, ident)
    check_pattern(pattern, EDGE, SEAM, COLOR, report["closed_shapes_count"])
    _check_transform(pattern.get("patternTransform"), 0.05, 0.03, 30.0)
    assert {k: v for k, v in selected.attrib.items() if k != "fill"} == {
        k: v for k, v in selected_before.attrib.items() if k != "fill"
    }
    others_before = _zone_polygons(side_before)
    others_after = _zone_polygons(side_after)
    assert len(others_before) == len(others_after)
    for old, new in zip(others_before, others_after, strict=True):
        if old is not selected_before:
            assert _canonical(new) == _canonical(old)
    openings_before = _openings(side_before)
    openings_after = _openings(side_after)
    assert [_canonical(n) for n in openings_after] == [
        _canonical(n) for n in openings_before
    ]
    children = list(side_after)
    selected_at = children.index(selected)
    assert all(children.index(node) > selected_at for node in openings_after)
    _assert_other_sides_unchanged(output, original, 0)


def test_zone_index_selects_repeated_role(svg_variants, tmp_path):
    original = svg_variants["ambiguous"]
    args = flags({**HEX_FLAGS, "--zone-index": 1})
    result = run_cli(tmp_path, original, args)
    report = assert_preserved(result, original)
    root = ElementTree.fromstring(result.output_path.read_text(encoding="utf-8"))
    before = ElementTree.fromstring(original)
    selected = _zone_polygon(_facade(root, 0), ZoneRole.MAIN, 1)
    ident = _pattern_id(selected)
    check_pattern(_defs_pattern(root, ident), EDGE, SEAM, COLOR,
                  report["closed_shapes_count"])
    untouched = _zone_polygon(_facade(before, 0), ZoneRole.MAIN, 0)
    assert _canonical(_zone_polygon(_facade(root, 0), ZoneRole.MAIN, 0)) == _canonical(
        untouched)


def test_both_operations_on_one_sheet(svg_variants, tmp_path):
    original = svg_variants["base"]
    args = flags({
        **DOOR_FLAGS,
        "--door-rows": 2,
        "--door-cols": 2,
        "--door-inset-m": 0.08,
        "--door-gap-m": 0.04,
        **HEX_FLAGS,
        "--hex-color": "#123456",
    })
    result = run_cli(tmp_path, original, args)
    report = assert_preserved(result, original)
    assert DOOR_KEYS | HEX_KEYS <= report.keys()
    assert report["panels_count"] == 4
    assert report["panel_w_m"] == pytest.approx(0.35)
    assert report["panel_h_m"] == pytest.approx(0.95)
    assert report["door_glass_count"] == 0
    assert report["door_variant"] is None
    assert report["phase_x_m"] == pytest.approx(0.0)
    assert report["phase_y_m"] == pytest.approx(0.0)
    assert report["angle_deg"] == pytest.approx(0.0)
    output = result.output_path.read_text(encoding="utf-8")
    root = ElementTree.fromstring(output)
    _assert_door_panels(root, 4, 0.35, 0.95)
    selected = _zone_polygon(_facade(root, 0), ZoneRole.MAIN)
    pattern = _defs_pattern(root, _pattern_id(selected))
    check_pattern(pattern, EDGE, SEAM, "#123456", report["closed_shapes_count"])
    _check_transform(pattern.get("patternTransform"), 0.0, 0.0, 0.0)
    _assert_other_sides_unchanged(output, original, 0)


REFUSALS = [
    pytest.param("base", flags({**DOOR_FLAGS, "--door-side": 5}), None,
                 id="door-side"),
    pytest.param("base", flags({**DOOR_FLAGS, "--door-id": "d99"}), None,
                 id="door-id"),
    pytest.param("base", flags({**DOOR_FLAGS, "--door-id": "w1_1"}), None,
                 id="door-not-opening"),
    pytest.param("doors", flags({**DOOR_FLAGS, "--door-id": "d2"}), None,
                 id="door-glazed"),
    pytest.param("base", flags({**DOOR_FLAGS, "--door-rows": 0}), None,
                 id="door-rows"),
    pytest.param("base", flags({**DOOR_FLAGS, "--door-cols": 0}), None,
                 id="door-cols"),
    pytest.param("base", flags({**DOOR_FLAGS, "--door-inset-m": 0}), None,
                 id="door-inset"),
    pytest.param("base", flags({**DOOR_FLAGS, "--door-gap-m": -0.01}), None,
                 id="door-gap"),
    pytest.param("base", flags({**DOOR_FLAGS, "--door-inset-m": 0.40,
                                "--door-gap-m": 0.20}), None,
                 id="door-panel-size"),
    pytest.param("base", flags({**HEX_FLAGS, "--zone-side": 9}), None,
                 id="zone-side"),
    pytest.param("base", flags({**HEX_FLAGS, "--zone-side": 1,
                                "--zone-role": "accent"}), None,
                 id="zone-missing"),
    pytest.param("ambiguous", flags(HEX_FLAGS), None,
                 id="zone-ambiguous"),
    pytest.param("base", flags({**HEX_FLAGS, "--hex-edge-m": 1e308}), None,
                 id="hex-period-overflow"),
    pytest.param("base", flags({**HEX_FLAGS, "--hex-edge-m": 0}), None,
                 id="hex-edge"),
    pytest.param("base", flags({**HEX_FLAGS, "--hex-seam-m": 0}), None,
                 id="hex-seam"),
    pytest.param("base", flags({**HEX_FLAGS, "--hex-seam-m": 0.32}), None,
                 id="hex-seam-wide"),
    pytest.param("base", flags({**HEX_FLAGS, "--hex-color": "beige"}), None,
                 id="hex-color"),
    pytest.param("base", flags({**HEX_FLAGS, "--hex-phase-x-m": "abc"}), None,
                 id="hex-phase"),
    pytest.param("base", flags({**HEX_FLAGS, "--hex-angle-deg": "abc"}), None,
                 id="hex-angle"),
    pytest.param("broken", flags(DOOR_FLAGS), None, id="broken-svg"),
    pytest.param("foreign", flags(DOOR_FLAGS), None, id="foreign-svg"),
    pytest.param("base", [], None, id="no-operation"),
    pytest.param("base", flags(DOOR_FLAGS), ("sheet.svg", "report.json"),
                 id="output-is-input"),
    pytest.param("base", flags(DOOR_FLAGS), ("out.svg", "sheet.svg"),
                 id="report-is-input"),
]


@pytest.mark.parametrize(("variant", "args", "names"), REFUSALS)
def test_refusals(svg_variants, tmp_path, variant, args, names):
    result = run_cli(tmp_path, svg_variants[variant], args,
                     names or ("out.svg", "report.json"))
    assert_refused(result)


def test_repeated_side_has_no_unambiguous_target(svg_variants, tmp_path):
    root = ElementTree.fromstring(svg_variants["base"])
    root.append(_facade(root, 0))
    assert_refused(run_cli(tmp_path, ElementTree.tostring(root, encoding="unicode"),
                           flags(HEX_FLAGS)))


def test_same_input_via_another_name_is_untouched(svg_variants, tmp_path):
    source = tmp_path / "sheet.svg"
    source.write_text(svg_variants["base"])
    (tmp_path / "out.svg").hardlink_to(source)
    result = run_cli(tmp_path, svg_variants["base"], flags(DOOR_FLAGS))
    assert result.input_path.read_bytes() == result.before
    assert result.code and result.stderr.strip()
    assert not result.report_path.exists()


def test_directory_as_report_rejected_before_output(svg_variants, tmp_path):
    (tmp_path / "report.json").mkdir()
    result = run_cli(tmp_path, svg_variants["base"], flags(HEX_FLAGS))
    assert result.code and result.stderr.strip()
    assert result.input_path.read_bytes() == result.before
    assert not result.output_path.exists()


def test_module_cli_writes_both_outputs(svg_variants, tmp_path, monkeypatch):
    source, output, report = (tmp_path / name for name in ("in.svg", "out.svg", "metrics.json"))
    source.write_text(svg_variants["base"])
    cmd = ["tools.vector_finish", "--input", str(source),
           "--output", str(output), "--report", str(report), *flags(HEX_FLAGS | DOOR_FLAGS)]
    monkeypatch.setattr(sys, "argv", cmd)
    monkeypatch.delitem(sys.modules, "tools.vector_finish", raising=False)
    with pytest.raises(SystemExit) as result:
        runpy.run_module("tools.vector_finish", run_name="__main__")
    assert result.value.code == 0
    assert parse_sheet_svg(output.read_text()) == parse_sheet_svg(source.read_text())
    metrics = json.loads(report.read_text())
    assert metrics["panels_count"] == 6 and metrics["closed_shapes_count"] > 0

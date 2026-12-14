"""gf#613 — геометрия одного листа в SVG, модели смотрелки, BIM и CAD."""

import io
import math
from xml.etree import ElementTree

import ezdxf
import pytest
from simple_house import with_side
from test_facade_drawing_2d import complex_sheet
from test_porch_roofs import terrace
from test_roof import L_HOUSE, T_HOUSE, U_HOUSE, wing_house
from test_style_elements import _facade_nodes, _glass_rects, _style_window

from genfacade import porch_roofs, roof_items, unfold
from genfacade.config import MuntinLook
from genfacade.render import dxf, ifc, svg
from genfacade.render.house3d import house_3d
from genfacade.schema import (
    ColumnStyle,
    ElementClass,
    OpeningVariant,
    PorchKind,
    PorchRoof,
    RailingStyle,
    RoofKind,
    VariantKind,
    WindowGrid,
)


def _cad(text):
    doc = ezdxf.read(io.StringIO(dxf.svg_to_dxf(text)))
    assert not doc.audit().has_errors
    return list(doc.modelspace())


def _lines(text, css):
    return [tuple(float(n.attrib[k]) for k in ("x1", "y1", "x2", "y2"))
            for n in _facade_nodes(text, "line") if n.get("class") == css]


@pytest.mark.parametrize("grid", list(WindowGrid))
def test_window_segments(house, cfg, grid, monkeypatch):
    fan = grid is WindowGrid.ARCH_FAN
    if fan:
        monkeypatch.setitem(cfg.derive.muntin, grid.value, MuntinLook(rays=1))
    e = _style_window(OpeningVariant(kind=VariantKind.ARCH if fan else VariantKind.REGULAR,
                                     cols=3, rows=1, muntin=grid))
    sheet = with_side(house, 1, elements=[e])
    drawing = svg.facade_svg(sheet.facades[1], svg.pen_for(sheet, cfg))
    lines = house_3d(sheet, cfg)["walls"][1]["openings"][0]["muntin"]["segments"]
    if grid in (WindowGrid.CRAFTSMAN, WindowGrid.ARCH_FAN):
        assert len(lines) == 4
    for actual, expected in zip(lines, _lines(drawing, "mullion"), strict=True):
        assert tuple(actual) == pytest.approx(expected, abs=1e-5)
        assert all(map(math.isfinite, actual))
    if fan:
        assert lines[-1][1] == pytest.approx(e.y_m + e.h_m - e.w_m / 2)


@pytest.mark.parametrize(("style", "count"), [
    ("double", 25), ("craftsman_glass", 4), ("scandi_top_glass", 4),
    ("colonial_transom", 19), ("sidelights", 0)])
@pytest.mark.parametrize("glazed", [False, True])
def test_door_segments(house, cfg, style, count, glazed):
    e = next(e for e in house.facades[0].elements if e.cls is ElementClass.DOOR)
    variant = OpeningVariant(kind=VariantKind.GLAZED) if glazed else None
    sheet = with_side(house, 0, elements=[e.model_copy(update={"variant": variant})])
    trim = sheet.spec.trim.model_copy(update={"door": style})
    sheet = sheet.model_copy(update={"spec": sheet.spec.model_copy(update={"trim": trim})})
    drawing = svg.facade_svg(sheet.facades[0], svg.pen_for(sheet, cfg))
    o = house_3d(sheet, cfg)["walls"][0]["openings"][0]
    segments = o["door"]["segments"]
    assert len(segments) == count
    assert o["muntin"] is None or not o["muntin"]["segments"]
    for line in _lines(drawing, "trim-line"):
        assert any(tuple(s) == pytest.approx(line, abs=1e-5) for s in segments)
    for pane, rect in zip(o["glass"], _glass_rects(drawing), strict=True):
        assert pane[3] > 0 and tuple(pane) == pytest.approx(rect, abs=1e-5)
    if not count:
        left, right = o["glass"][:2]
        x, _, width, _ = o["door"]["box"]
        assert (x, x + width) == pytest.approx((left[0] + left[2], right[0]))


@pytest.mark.parametrize("outline", [L_HOUSE, T_HOUSE, U_HOUSE])
def test_wing_gutters(outline, cfg):
    sheet, _ = wing_house(outline, RoofKind.HIP)
    sheet = sheet.model_copy(update={"spec": sheet.spec.model_copy(update={"gutters": True})})
    corners = unfold.plan_corners([f.side for f in sheet.facades])
    view = next(v for v in svg.views_of(sheet, "ABCDEFGH") if 2 in v.sides)
    items = svg._view_items(sheet, corners, view, cfg)
    gutters = [p for k, p in items if k is roof_items.ItemKind.GUTTER
               and max(x for x, _ in p) - min(x for x, _ in p) > 1]
    assert len(gutters) >= len(view.sides)
    assert len(set(map(tuple, gutters))) == len(gutters)


def test_open_courtyard(cfg):
    deep = [(x, 3 if y == 5 else y) for x, y in U_HOUSE]
    sheet, _ = wing_house(deep)
    porch = PorchRoof(side=4, x_m=(0.5, 2.5), depth_m=1, bottom_m=2, top_m=2.5,
                      kind=PorchKind.SHED, posts=2)
    spec = sheet.spec.model_copy(update={"porch_roofs": [porch]})
    sheet = sheet.model_copy(update={"spec": spec})
    corners = unfold.plan_corners([f.side for f in sheet.facades])
    views = svg.views_of(sheet, "ABCDEFGH")
    assert [v.sides for v in views if svg._view_awnings(sheet, corners, v, cfg)] == [
        next(v.sides for v in views if 4 in v.sides)]


def test_terrace_across_formats(cfg):
    sheet = terrace(wing_walls=True)
    (awning,) = porch_roofs.find(sheet, cfg)
    text = svg.sheet_svg(sheet, cfg)
    wings = [n for n in ElementTree.fromstring(text).iter() if n.get("class") == "porch-wing"]
    decks = house_3d(sheet, cfg)["items"]["decks"]
    walls = [d for d in decks if d["kind"] is None]
    assert len(walls) == len(awning.wing_walls) == 2 and wings
    assert [d["footprint"] for d in walls] == [w.ring for w in awning.wing_walls]
    cad = [e for e in _cad(text) if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == dxf.WALLS]
    for wing in wings:
        pts = [tuple(map(float, s.split(","))) for s in wing.attrib["points"].split()]
        assert any(_edges(e.get_points("xy")) == pytest.approx(_edges(pts)) for e in cad)
    assert ifc.house_ifc(sheet, cfg).count("IFCWALL(") == len(sheet.facades) + len(walls)


def _edges(points):
    return [math.dist(a, b) for a, b in zip(points, points[1:], strict=False)]


@pytest.mark.parametrize("style", list(RailingStyle))
def test_ifc_members(cfg, style):
    sheet = terrace(railing=True)
    p = sheet.spec.porch_roofs[0].model_copy(update={
        "column_style": ColumnStyle.CRAFTSMAN, "railing_style": style})
    spec = sheet.spec.model_copy(update={"porch_roofs": [p]})
    sheet = sheet.model_copy(update={"spec": spec})
    a, = porch_roofs.find(sheet, cfg)
    text = ifc.house_ifc(sheet, cfg)
    assert text.count("IFCRAILING(") == len(a.rails) > 0
    assert text.count("IFCEXTRUDEDAREASOLIDTAPERED(") >= len(a.posts) > 0


def test_ifc_corner(cfg):
    corner = complex_sheet("st-21969")
    assert ifc.house_ifc(corner, cfg).count("IFCCOLUMN(") == len(
        house_3d(corner, cfg)["items"]["posts"])


def test_ifc_water(house, cfg):
    spec = house.spec.model_copy(update={"gutters": True, "roof":
        cfg.models.spec.roof_shape.roof(RoofKind.GABLE, "roof")})
    sheet = house.model_copy(update={"spec": spec})
    items = house_3d(sheet, cfg)["items"]
    text = ifc.house_ifc(sheet, cfg)
    assert text.count("IFCPIPEFITTING(") >= len(items["pipes"]) > 0
    assert text.count(".RIGIDSEGMENT.") == 3 * len(items["pipes"])
    for p in items["pipes"]:
        for a, b in zip(p["path"], p["path"][1:], strict=False):
            assert f",{math.dist(a, b):.6f});" in text
        assert f',{p["diameter"] * roof_items.PIPE_SCALE / 2:.6f});' in text
    for g in items["gutters"]:
        length = math.hypot(math.dist(g["a"], g["b"]), g["za"] - g["zb"])
        assert f",{length:.6f});" in text
        direction = (g["zb"] - g["za"]) / length
        assert f",{direction:.6f}));" in text


def test_cad_arc_and_layers():
    entities = _cad("""<svg viewBox="0 0 10 10"><g transform="translate(2,1)">
      <polygon class="cast-shadow" points="0,0 1,0 1,1"/>
      <polygon class="step-wall" points="0,0 1,0 1,1"/>
      <path d="M 0 0 L 0 2 A 1 1 0 0 0 1 1 L 1 0 Z"/>
    </g></svg>""")
    assert [e.dxf.layer for e in entities] == [dxf.WALLS, dxf.FINISH]
    arc = entities[-1]
    assert arc.closed and len(arc) > 4
    for point in arc.get_points("xy")[1:-1]:
        assert math.dist(point, (2, 8)) == pytest.approx(1)

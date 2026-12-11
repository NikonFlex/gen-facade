"""Доводка 2D-листа фасадов (gf#518): синхронизация с 3D, швы, графика по ГОСТ 21.501-2018."""

import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
import test_skylights
from test_porch_roofs import CFG, LONG, terrace
from test_roof import bare

from genfacade import porch_roofs, roof
from genfacade.datasets import manual
from genfacade.render.parse import parse_sheet_svg
from genfacade.render.svg import sheet_svg, tops
from genfacade.schema import Element, ElementClass, RoofKind

NS = "{http://www.w3.org/2000/svg}"
ROOT = Path(__file__).parents[2]


def svg_root(sheet) -> ElementTree.Element:
    return ElementTree.fromstring(sheet_svg(sheet, CFG))


def facade_group(root: ElementTree.Element, k: int) -> ElementTree.Element:
    return next(g for g in root.findall(f"{NS}g") if g.get("data-side") == str(k))


def test_gable_is_merged_with_the_wall_without_a_seam():
    """Фронтон слит с силуэтом стены (gf#518): один внешний контур, верх — конёк, а не линия по
    карнизу; контур тот же, что у 3D (`roof.merged_walls`)."""
    sheet = bare(RoofKind.GABLE)
    merged = roof.merged_walls(sheet)
    assert merged
    root = svg_root(sheet)
    for k in merged:
        outlines = [p for p in facade_group(root, k).findall(f"{NS}polygon")
                    if p.get("class") == "outline"]
        assert len(outlines) == 1
        ys = [float(pair.split(",")[1]) for pair in outlines[0].get("points").split()]
        assert max(ys) > sheet.spec.eaves_m + 0.1


def test_flat_roof_is_a_plate_of_roof_thickness():
    """Плоская кровля — плита толщиной `roof.thickness_m` на карнизе, как в 3D (gf#518)."""
    sheet = bare(RoofKind.FLAT)
    plate = tops(sheet, CFG)[0].roof
    assert plate
    assert max(y for _, y in plate[0]) == pytest.approx(
        sheet.spec.eaves_m + CFG.sheet.roof.thickness_m)
    assert 'class="roof"' in sheet_svg(sheet, CFG)


def test_skylight_frame_is_dark_and_glass_is_glass():
    """Рама мансардного окна — тёмная, стекло — цветом стекла (gf#518)."""
    root = svg_root(test_skylights.house(2))
    frames = [n for n in root.iter() if n.get("class") == "skylight"]
    glasses = [n for n in root.iter() if n.get("class") == "skylight-glass"]
    assert frames and glasses
    assert {n.get("fill") for n in frames} == {"#2b2b2b"}
    assert {n.get("fill") for n in glasses} == {CFG.library.fill.glass}


def test_deck_and_steps_survive_settled_by_taking_tops_before_it():
    """Настил и ступени строятся по размеченному крыльцу до `porch_roofs.settled` (gf#518): без
    двери под навесом прежний порядок терял крыльцо и настил вместе с ним."""
    sheet = terrace(porch=True)
    front = sheet.facades[0]
    no_door = [e for e in front.elements if e.cls is not ElementClass.DOOR]
    sheet = sheet.model_copy(update={"facades": [
        front.model_copy(update={"elements": no_door}), *sheet.facades[1:]]})
    assert any(e.cls is ElementClass.PORCH for e in sheet.facades[0].elements)
    svg = sheet_svg(sheet, CFG)
    assert 'class="porch-deck"' in svg and 'class="porch-step"' in svg


def test_awning_posts_stand_on_the_deck_not_through_it():
    """Столб навеса опирается на верх настила, а не пробивает его до земли (gf#518)."""
    sheet = terrace()
    posts = [shape for part, shape in tops(sheet, CFG)[LONG].awnings
             if part is porch_roofs.Part.POST]
    assert posts
    assert all(min(y for _, y in shape) == pytest.approx(sheet.spec.plinth_m)
               for shape in posts)


@pytest.mark.parametrize(("mark", "css_class"),
                         [({"wing_walls": True}, "porch-wing"),
                          ({"railing": True}, "porch-rail")])
def test_wing_walls_and_railings_are_drawn_in_2d(mark, css_class):
    """Боковые стенки и ограждение террасы, как в 3D, есть и на листе (gf#518)."""
    assert f'class="{css_class}"' in sheet_svg(terrace(**mark), CFG)


def test_corner_posts_of_a_unified_roof_are_drawn_in_2d():
    """Угловая колонна под единой крышей видна и на листе (gf#518)."""
    markup = manual.read(ROOT / "markup/stroim/st-21969.toml")
    sheet = manual.house(markup, CFG.data.manual)[0].sheet
    assert porch_roofs.corner_posts(sheet, CFG)
    assert 'class="porch-column"' in sheet_svg(sheet, CFG)


def _stroke(css: str, selector: str) -> float:
    """Толщина из правила: селектор может стоять в списке через запятую."""
    found = re.search(rf"{re.escape(selector)}(?:\s*,[^{{}}]*)?\s*\{{[^}}]*"
                      r"stroke-width:\s*([0-9.]+)px", css)
    assert found, selector
    return float(found.group(1))


def test_line_width_hierarchy_and_new_decor_classes():
    """Иерархия толщин ГОСТ 2.303-68 и классы новой графики (gf#518)."""
    css = (ROOT / "genfacade/config/sheet.css").read_text()
    assert _stroke(css, ".ground") == 0.08
    assert _stroke(css, ".outline") == 0.04
    assert _stroke(css, '.facade [data-cls="window"]') == 0.025
    assert _stroke(css, ".mullion") == 0.015
    assert ".roof-outline" in css
    assert ".cast-shadow" in css and ".dim-line" in css and ".window-sash" in css


def test_cast_shadow_under_the_eaves():
    """Под свесом скатной кровли — мягкая падающая тень на верх стены (gf#518)."""
    svg = sheet_svg(bare(RoofKind.GABLE), CFG)
    assert 'class="cast-shadow"' in svg
    assert 'fill-opacity="0.14"' in svg and 'stroke="none"' in svg


def test_ridge_mark_and_dimension_chain():
    """Отметка конька выше карниза и габаритная цепочка между крайними осями в мм (gf#518)."""
    sheet = bare(RoofKind.GABLE)
    svg = sheet_svg(sheet, CFG)
    ridge = max(y for top in tops(sheet, CFG) if top.roof
                for shape in top.roof for _, y in shape)
    assert f"+{ridge:.3f}".replace(".", ",") in svg
    assert 'class="dim-line"' in svg
    millimetres = f"{round(sheet.facades[0].side.length_m * 1000):,}".replace(",", " ")
    assert millimetres in svg


def test_molding_is_under_the_window_and_trim_over_it(lay_out):
    """Z-order элементов стены: наличник до окна, подоконник и козырёк после (gf#518)."""
    sheet = lay_out()
    front = sheet.facades[0]
    window = next(e for e in front.elements if e.cls is ElementClass.WINDOW)
    molding = Element(id="m1", cls=ElementClass.MOLDING, x_m=window.x_m - 0.1,
                      y_m=window.y_m - 0.1, w_m=window.w_m + 0.2, h_m=window.h_m + 0.2,
                      parent=window.id, floor=1)
    rest = [e for e in front.elements if e.id != window.id]
    facades = [front.model_copy(update={"elements": [*rest, window, molding]}),
               *sheet.facades[1:]]  # наличник стоит в списке после окна — и всё равно ниже
    order = [e.id for e in parse_sheet_svg(sheet_svg(
        sheet.model_copy(update={"facades": facades}), CFG))[0][0]]
    assert order.index(molding.id) < order.index(window.id)


def test_parse_reads_the_decorated_sheet_without_loss():
    """Разбор листа по-прежнему видит все элементы и зоны: декор без `data-*` (gf#518)."""
    sheet = bare(RoofKind.GABLE)
    parsed = parse_sheet_svg(sheet_svg(sheet, CFG))
    assert set(parsed) == set(range(len(sheet.facades)))
    for k, (elements, zones) in parsed.items():
        assert {e.id for e in elements} == {e.id for e in sheet.facades[k].elements}
        assert len(zones) == len(sheet.facades[k].zones)

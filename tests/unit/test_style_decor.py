"""Стилевой фасадный декор (gf#542): балки фахверка, угловой руст и пилястры — 2D и 3D."""

from xml.etree import ElementTree

import pytest
import shapely

from genfacade.render.decor import DecorPart, wall_decor
from genfacade.render.house3d import house_3d
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    EPS,
    OPENINGS,
    FacadeSheet,
    SideFacade,
    WallDecorKind,
)

NS = "{http://www.w3.org/2000/svg}"
DECOR_STYLES = {
    "chalet": WallDecorKind.HALF_TIMBER,
    "classic": WallDecorKind.QUOINS,
    "american": WallDecorKind.QUOINS,
    "english": WallDecorKind.PILASTERS,
}
ALL_STYLES = ["classic", "modern", "scandinavian", "barnhouse", "chalet", "russian",
              "russian_timber", "american", "craftsman", "prairie", "mediterranean", "english"]


def styled(house: FacadeSheet, style: str) -> FacadeSheet:
    """Тот же дом в другом стиле: декор выбирается по стилю, геометрия стен — как была."""
    return house.model_copy(update={"spec": house.spec.model_copy(update={"style": style})})


def all_pieces(sheet: FacadeSheet, cfg) -> list:
    return [p for f in sheet.facades for p in wall_decor(f, sheet.spec, cfg).pieces]


def opening_boxes(f: SideFacade) -> list[shapely.Polygon]:
    return [shapely.box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
            for e in f.elements if e.cls in OPENINGS]


def test_every_style_names_its_wall_decor(cfg):
    """У всех 12 стилей есть настройка декора: фахверк — у `chalet`, руст — у `classic` и
    `american`, пилястры — у `english`, остальные — без декора."""
    assert set(cfg.styles.styles) == set(ALL_STYLES)
    for name in ALL_STYLES:
        assert cfg.styles.styles[name].wall_decor is DECOR_STYLES.get(name, WallDecorKind.NONE)
    assert set(DECOR_STYLES.values()) == {WallDecorKind.HALF_TIMBER, WallDecorKind.QUOINS,
                                          WallDecorKind.PILASTERS}


@pytest.mark.parametrize("style", sorted(DECOR_STYLES))
def test_decor_is_clipped_around_openings(house, cfg, style):
    """Балки, руст и пилястры не перекрывают окна и двери: пересечение каждого куска с проёмом
    пустое, а куски лежат в пределах стены."""
    sheet = styled(house, style)
    for f in sheet.facades:
        pieces = wall_decor(f, sheet.spec, cfg).pieces
        assert pieces
        blockers = opening_boxes(f)
        top = max(y for _, y in f.silhouette)
        for piece in pieces:
            poly = shapely.Polygon(piece.shape)
            assert poly.area > EPS
            for blocked in blockers:
                assert poly.intersection(blocked).area <= EPS
            assert min(x for x, _ in piece.shape) >= -EPS
            assert max(x for x, _ in piece.shape) <= f.side.length_m + EPS
            assert min(y for _, y in piece.shape) >= sheet.spec.plinth_m - EPS
            assert max(y for _, y in piece.shape) <= top + EPS


def test_half_timber_has_posts_rails_and_braces(house, cfg):
    """Фахверк — сетка: вертикальные стойки по краям, горизонтальные ригели по полу этажа и
    диагональные укосины в крайних пролётах."""
    parts = {p.part for p in all_pieces(styled(house, "chalet"), cfg)}
    assert {DecorPart.POST, DecorPart.RAIL, DecorPart.BRACE} <= parts


def test_quoins_alternate_at_both_edges(house, cfg):
    """Руст — только у левого и правого края стены: камни высотой 0,3 м чередуют длину 0,6 и
    0,4 м."""
    f = house.facades[0].model_copy(update={"elements": []})
    sheet = styled(house, "classic").model_copy(update={"facades": [
        f, *house.facades[1:]]})
    look = cfg.styles.decor
    quoins = [p for p in wall_decor(f, sheet.spec, cfg).pieces if p.part is DecorPart.QUOIN]
    left = sorted((p for p in quoins if min(x for x, _ in p.shape) <= EPS),
                  key=lambda p: min(y for _, y in p.shape))
    right = sorted((p for p in quoins if max(x for x, _ in p.shape) >= f.side.length_m - EPS),
                   key=lambda p: min(y for _, y in p.shape))
    assert left and right
    for column in (left, right):
        widths = [max(x for x, _ in p.shape) - min(x for x, _ in p.shape) for p in column]
        assert widths == pytest.approx([look.quoin_long_m, look.quoin_short_m]
                                       * (len(widths) // 2) + [look.quoin_long_m]
                                       * (len(widths) % 2))
        assert all(max(y for _, y in p.shape) - min(y for _, y in p.shape)
                   <= look.quoin_h_m + EPS for p in column)


def test_pilasters_have_base_shaft_and_capital(house, cfg):
    """Пилястра — столб по краям стены: база, ствол и капитель, высота базы и капители 0,25 м."""
    f = house.facades[0].model_copy(update={"elements": []})
    sheet = styled(house, "english").model_copy(update={"facades": [
        f, *house.facades[1:]]})
    look = cfg.styles.decor
    pieces = wall_decor(f, sheet.spec, cfg).pieces
    assert {p.part for p in pieces} == {DecorPart.BASE, DecorPart.SHAFT, DecorPart.CAPITAL}
    left = [p for p in pieces if min(x for x, _ in p.shape) <= EPS]
    right = [p for p in pieces if max(x for x, _ in p.shape) >= f.side.length_m - EPS]
    for column in (left, right):
        assert len(column) == 3
        base = next(p for p in column if p.part is DecorPart.BASE)
        capital = next(p for p in column if p.part is DecorPart.CAPITAL)
        shaft = next(p for p in column if p.part is DecorPart.SHAFT)
        assert max(y for _, y in base.shape) - min(y for _, y in base.shape) == pytest.approx(
            look.pilaster_base_m)
        assert max(y for _, y in capital.shape) - min(y for _, y in capital.shape) == pytest.approx(
            look.pilaster_capital_m)
        width = max(x for x, _ in shaft.shape) - min(x for x, _ in shaft.shape)
        assert width == pytest.approx(look.pilaster_w_m)


def test_decor_is_drawn_under_the_openings_in_2d(house, cfg):
    """На листе декор лежит поверх стены, но до проёмов: полигоны идут раньше окон в группе
    стены; у стиля без декора их нет."""
    sheet = styled(house, "classic")
    group = next(g for g in ElementTree.fromstring(sheet_svg(sheet, cfg)).iter(f"{NS}g")
                 if g.get("class") == "facade" and g.get("data-side") == "0")
    names = [child.get("class") or "" for child in group]
    decor_at = next(i for i, name in enumerate(names) if name.startswith("wall-decor"))
    first_opening = next(i for i, child in enumerate(group)
                         if child.get("data-cls") in {c.value for c in OPENINGS})
    assert decor_at < first_opening
    assert "class=\"wall-decor-quoins\"" in sheet_svg(sheet, cfg)
    assert "wall-decor" not in sheet_svg(styled(house, "modern"), cfg)


@pytest.mark.parametrize(("style", "depth"), [
    ("chalet", "half_timber_out_m"), ("classic", "quoins_out_m"), ("english", "pilasters_out_m")])
def test_3d_decor_projects_by_style(house, cfg, style, depth):
    """В 3D декор выступает из стены: балки на 0,025 м, руст на 0,03 м, пилястры на 0,04 м; куски
    не выходят за стену и не заходят в проёмы."""
    sheet = styled(house, style)
    data = house_3d(sheet, cfg)
    want = getattr(cfg.styles.decor, depth)
    for wall, f in zip(data["walls"], sheet.facades, strict=True):
        assert wall["decor_kind"] is DECOR_STYLES[style]
        assert wall["decor"]
        for piece in wall["decor"]:
            assert piece["depth"] == pytest.approx(want)
            assert piece["color"]
            poly = shapely.Polygon(piece["points"])
            for blocked in opening_boxes(f):
                assert poly.intersection(blocked).area <= EPS
            assert min(x for x, _ in piece["points"]) >= -EPS
            assert max(x for x, _ in piece["points"]) <= wall["length_m"] + EPS


def test_style_without_decor_has_no_decor_3d(house, cfg):
    """Стиль без декора (`modern`) не даёт ни кусков в 3D, ни слоя на листе."""
    sheet = styled(house, "modern")
    assert all(w["decor"] == [] and w["decor_kind"] is WallDecorKind.NONE
               for w in house_3d(sheet, cfg)["walls"])

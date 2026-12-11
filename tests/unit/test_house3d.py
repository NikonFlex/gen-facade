"""Дом объёмом для смотрелки: стены по контуру, лицом наружу, фасад стороны — текстурой."""

import math
from pathlib import Path

import pytest
from test_roof import L_HOUSE, wing_house
from test_unfold import L_SIDES, sides_of

from genfacade import porch_roofs, roof
from genfacade.datasets import manual
from genfacade.datasets.synthetic import build
from genfacade.render import hatch
from genfacade.render.house3d import _gable_walls, house_3d
from genfacade.render.sheet_format import num
from genfacade.render.svg import element_fill, pen_for, sheet_svg
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FacadeSheet,
    OpeningVariant,
    Roof,
    RoofKind,
    SideFacade,
    VariantKind,
    WallGable,
    ZoneRole,
)
from genfacade.unfold import unfold


def _l_house(house: FacadeSheet) -> FacadeSheet:
    """Простой дом на Г-образном контуре из test_unfold.py: шесть стен без элементов."""
    facades = [SideFacade(side=s) for s in sides_of(L_SIDES)]
    return unfold(house.model_copy(update={"facades": facades}))


def _flat_roofed(sheet: FacadeSheet) -> FacadeSheet:
    """Дом под плоской крышей: карниз у него — выступ (под скатом — полоса на стене, gf#320)."""
    return sheet.model_copy(update={"spec": sheet.spec.model_copy(
        update={"roof": Roof(kind=RoofKind.FLAT)}), "roofs": [], "wall_gables": []})


@pytest.fixture(params=["rectangle", "l-shape"])
def sheet(request, house) -> FacadeSheet:
    return house if request.param == "rectangle" else _l_house(house)


def test_walls_close_the_contour(sheet, cfg):
    """Правый край стены — левый край предыдущей: стены идут без щелей по обходу контура."""
    walls = house_3d(sheet, cfg)["walls"]
    assert len(walls) == len(sheet.facades)
    for prev, wall in zip(walls[-1:] + walls[:-1], walls, strict=True):
        assert wall["right"] == pytest.approx(prev["left"])
        assert math.dist(wall["left"], wall["right"]) == pytest.approx(wall["length_m"])


def test_wall_faces_outward_left_to_right(sheet, cfg):
    """Снаружи (смотрим против нормали) левый край стены — слева: x фасада идёт от него."""
    for wall in house_3d(sheet, cfg)["walls"]:
        (lx, ly), (rx, ry), (nx, ny) = wall["left"], wall["right"], wall["normal"]
        # Для смотрящего против нормали левая рука — нормаль, повёрнутая на −90°.
        assert (lx - rx) * ny + (ly - ry) * (-nx) == pytest.approx(wall["length_m"])


def test_wall_outline_follows_its_silhouette(sheet, cfg):
    """Обводка стены — по силуэту (gf#431): у стены со ступенью рамка во всю высоту висела бы
    над нижней частью; силуэт у стены есть — он и идёт в выгрузку, высота — его верх."""
    for wall, f in zip(house_3d(sheet, cfg)["walls"], sheet.facades, strict=True):
        assert f.silhouette and wall["outline"] == f.silhouette
        assert wall["height_m"] == pytest.approx(max(y for _, y in f.silhouette))


def test_wall_texture_is_the_facade(house, cfg):
    """SVG стены — ровно стена (длина × карниз), с элементами листа, кроме выступов, без
    подписей и осей."""
    data = house_3d(house, cfg)
    look = cfg.viewer.house3d
    for wall, facade in zip(data["walls"], house.facades, strict=True):
        assert f'viewBox="0 0 {num(wall["length_m"])} {num(data["eaves_m"])}"' in wall["svg"]
        flat = [e for e in facade.elements if e.cls not in look.relief_cls]
        assert all(f'data-id="{e.id}"' in wall["svg"] for e in flat)
        assert "<text" not in wall["svg"]


def test_wall_glazing_is_drawn_from_windows(house, cfg):
    """gf#529: у каждой стены есть `glazing` — остекление окон в метрах фасада. По нему режим
    «Презентация» строит 3D-стёкла: плоскость стены бликует только в окнах. Многоугольники не
    выходят за грань стены."""
    data = house_3d(house, cfg)
    with_windows = [(wall, f) for wall, f in zip(data["walls"], house.facades, strict=True)
                    if any(e.cls is ElementClass.WINDOW for e in f.elements)]
    assert with_windows
    for wall, f in with_windows:
        inside = [e for e in f.elements if e.cls is ElementClass.WINDOW
                  and e.y_m + e.h_m <= wall["height_m"] + EPS]
        assert len(wall["glazing"]) == len(inside)
        for poly in wall["glazing"]:
            assert len(poly) >= 3
            for x, y in poly:
                assert -EPS <= x <= wall["length_m"] + EPS
                assert -EPS <= y <= wall["height_m"] + EPS


def _one_window(house: FacadeSheet, cfg) -> tuple[int, dict, SideFacade, Element]:
    """Стена ровно с одним окном: по ней сверяем 3D-стекло с рамкой без выбора из нескольких."""
    data = house_3d(house, cfg)
    k = next(k for k, f in enumerate(house.facades)
             if sum(e.cls is ElementClass.WINDOW for e in f.elements) == 1)
    f = house.facades[k]
    e = next(e for e in f.elements if e.cls is ElementClass.WINDOW)
    return k, data["walls"][k], f, e


def test_glazing_is_inset_from_the_frame(house, cfg):
    """Окно в 3D-стекле уже рамки на `glazing_inset_m`: переплёты и рама остаются видны на
    текстуре, стекло не налезает на них."""
    look = cfg.viewer.house3d
    _, wall, _, e = _one_window(house, cfg)
    [poly] = wall["glazing"]
    xs = [x for x, _ in poly]
    ys = [y for _, y in poly]
    assert min(xs) == pytest.approx(e.x_m + look.glazing_inset_m)
    assert max(xs) == pytest.approx(e.x_m + e.w_m - look.glazing_inset_m)
    assert min(ys) == pytest.approx(e.y_m + look.glazing_inset_m)
    assert max(ys) == pytest.approx(e.y_m + e.h_m - look.glazing_inset_m)


def test_glazing_covers_glazed_doors(house, cfg):
    """Остеклённая дверь (`glazed`/`transom`) тоже даёт 3D-стекло: у стены с дверью без стекла
    `glazing` меньше, с фрамугой — на одну область больше."""
    plain = house_3d(house, cfg)
    door_at = next(k for k, f in enumerate(house.facades)
                   if any(e.cls is ElementClass.DOOR for e in f.elements))
    facades = [f.model_copy(update={"elements": [
        e.model_copy(update={"variant": OpeningVariant(kind=VariantKind.TRANSOM)})
        if e.cls is ElementClass.DOOR else e for e in f.elements]}) for f in house.facades]
    glassed = house_3d(house.model_copy(update={"facades": facades}), cfg)
    assert (len(glassed["walls"][door_at]["glazing"])
            == len(plain["walls"][door_at]["glazing"]) + 1)


def test_arch_window_glazing_follows_its_contour(house, cfg):
    """Арочное окно — не прямоугольник: контур стекла идёт по дуге (`window_shape`), точек больше
    четырёх, и все внутри рамки."""
    k, _, f, e = _one_window(house, cfg)
    arched = e.model_copy(update={"variant": OpeningVariant(kind=VariantKind.ARCH)})
    facades = list(house.facades)
    facades[k] = f.model_copy(update={"elements": [
        arched if x.id == e.id else x for x in f.elements]})
    wall = house_3d(house.model_copy(update={"facades": facades}), cfg)["walls"][k]
    [poly] = wall["glazing"]
    assert len(poly) > 4
    assert all(e.x_m - EPS <= x <= e.x_m + e.w_m + EPS for x, _ in poly)
    assert all(e.y_m - EPS <= y <= e.y_m + e.h_m + EPS for _, y in poly)



    """gf#277: подоконник, карниз, козырёк и цоколь стоят выступом, а на текстуре стены их нет —
    иначе под углом видны оба со сдвигом. На листе фасадов они остаются."""
    look = cfg.viewer.house3d
    sheet = next(s for s in (_flat_roofed(build.sample(k, cfg).sheet) for k in range(20))
                 if any(e.cls in look.relief_cls for f in s.facades for e in f.elements)
                 and any(z.role in look.relief_role for f in s.facades for z in f.zones))
    sheet_svg_text = sheet_svg(sheet, cfg)
    for wall, facade in zip(house_3d(sheet, cfg)["walls"], sheet.facades, strict=True):
        raised = [e for e in facade.elements if e.cls in look.relief_cls]
        zones = [z for z in facade.zones if z.role in look.relief_role]
        assert len(wall["relief"]) == len(raised) + len(zones)
        for e in raised:
            assert f'data-id="{e.id}"' not in wall["svg"]
            assert f'data-id="{e.id}"' in sheet_svg_text
        for z in zones:
            assert f'data-role="{z.role}"' not in wall["svg"]
    assert all(f'data-role="{z.role}"' in sheet_svg_text
               for f in sheet.facades for z in f.zones if z.role in look.relief_role)


def test_plinth_and_cornice_stand_out(cfg):
    """Хозяин 03.11: цоколь и карниз — объёмом. У стены синтетики с карнизом и цоколем выступы —
    рамкой того же элемента или зоны, глубиной из `[house3d]` и цветом листа."""
    sheet = next(s for s in (_flat_roofed(build.sample(k, cfg).sheet) for k in range(20))
                 if any(e.cls is ElementClass.CORNICE for f in s.facades for e in f.elements)
                 and any(z.role is ZoneRole.PLINTH for f in s.facades for z in f.zones))
    look, pen = cfg.viewer.house3d, pen_for(sheet, cfg)
    for wall, facade in zip(house_3d(sheet, cfg)["walls"], sheet.facades, strict=True):
        boxes = {(b["x0"], b["y0"], b["x1"], b["y1"]): b for b in wall["relief"]}
        for e in facade.elements:
            if e.cls is ElementClass.CORNICE:
                got = boxes[(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)]
                assert got["depth"] == look.relief_cls[e.cls]
                assert got["color"] == element_fill(e, pen)
        plinths = [z for z in facade.zones if z.role is ZoneRole.PLINTH]
        raised = [e for e in facade.elements if e.cls in look.relief_cls]
        assert len(wall["relief"]) == len(plinths) + len(raised)
        deep = look.relief_role[ZoneRole.PLINTH]
        assert sum(b["depth"] == deep for b in wall["relief"]) >= len(plinths)


def _rich_houses(cfg) -> list[FacadeSheet]:
    """Синтетические дома, где есть и крыльцо, и козырёк, и подоконник, и карниз, — с видами
    козырька и подоконника на любой вкус."""
    need = {ElementClass.PORCH, ElementClass.CANOPY, ElementClass.SILL, ElementClass.CORNICE}
    found = [s for s in (_flat_roofed(build.sample(k, cfg).sheet) for k in range(120))
             if need <= {e.cls for f in s.facades for e in f.elements}]
    assert {s.spec.trim.canopy for s in found} >= {*cfg.derive.canopy}
    assert {s.spec.trim.sill for s in found} >= {*cfg.derive.sill}
    return found


@pytest.mark.slow
def test_relief_tells_its_class_and_kind(cfg):
    """gf#305: форму выступа строит просмотр по его классу и форме — `house_3d` отдаёт класс
    (элемент) или роль (зона), а у козырька и подоконника — форма записи вида дома (derive.toml)."""
    kinds = {ElementClass.CANOPY: "canopy", ElementClass.SILL: "sill"}
    seen = set()
    for sheet in _rich_houses(cfg):
        for wall, facade in zip(house_3d(sheet, cfg)["walls"], sheet.facades, strict=True):
            raised = [e for e in facade.elements if e.cls in cfg.viewer.house3d.relief_cls]
            got = [b for b in wall["relief"] if b["cls"] is not None]
            assert [b["cls"] for b in got] == [e.cls for e in raised]
            assert [b["role"] for b in wall["relief"] if b["cls"] is None] == [
                z.role for z in facade.zones if z.role in cfg.viewer.house3d.relief_role]
            for b in got:
                kind = getattr(sheet.spec.trim, kinds[b["cls"]]) if b["cls"] in kinds else None
                want = cfg.derive.look(kinds[b["cls"]], kind).shape if kind else None
                assert b["shape"] == want, b["cls"]
                seen.add((b["cls"], b["shape"]))
    assert {(ElementClass.CANOPY, k.shape) for k in cfg.derive.canopy.values()} <= seen
    assert {(ElementClass.SILL, k.shape) for k in cfg.derive.sill.values()} <= seen
    assert {c for c, _ in seen} >= {ElementClass.CORNICE, ElementClass.PORCH}


def _porch_of_height(cfg, height_m: float) -> dict:
    """Крыльцо дома с высотой `height_m`, как его отдаёт `house_3d`."""
    sheet = _rich_houses(cfg)[0]
    facades = [f.model_copy(update={"elements": [
        e.model_copy(update={"h_m": height_m}) if e.cls is ElementClass.PORCH else e
        for e in f.elements]}) for f in sheet.facades]
    walls = house_3d(sheet.model_copy(update={"facades": facades}), cfg)["walls"]
    return next(b for w in walls for b in w["relief"] if b["cls"] is ElementClass.PORCH)


@pytest.mark.slow
@pytest.mark.parametrize(("height_m", "steps"), [(0.61, 4), (7 * 0.17, 7), (0.17, 1), (0.18, 2)])
def test_porch_steps_from_height(cfg, height_m, steps):
    """Число ступеней — высота крыльца, поделённая на высоту ступени (0,17 м), вверх: 0,61 м —
    четыре; ровно семь ступеней (7 × 0,17 = 1,1900000000000002 в двоичной дроби) не становятся
    восемью."""
    assert cfg.viewer.house3d.riser_m == 0.17
    assert _porch_of_height(cfg, height_m)["steps"] == steps


def test_corner_is_convex_or_not(sheet, cfg):
    """Выпуклость левого угла стены — от неё зависит стык карнизов на углу: у прямоугольника все
    углы выпуклые, у Г-образного дома внутренний угол — левый у четвёртой стороны (индекс 3)."""
    got = [w["convex_left"] for w in house_3d(sheet, cfg)["walls"]]
    assert got == ([True] * 4 if len(got) == 4 else [True, True, True, False, True, True])


def test_cornice_under_slope_is_a_band_flat_roof_covers_it(cfg, rect_cfg):
    """gf#320, хозяин 07.11: «карниз выпирает за крышу». Под скатом карниз — полоса на стене под
    свесом, а не выступ сквозь кровлю; у плоской крыши плита шире плана на вынос карниза."""
    sheet = next(s for s in (build.sample(k, rect_cfg).sheet for k in range(20))
                 if any(e.cls is ElementClass.CORNICE for f in s.facades for e in f.elements))
    gable = sheet.model_copy(update={"spec": sheet.spec.model_copy(update={
        "roof": cfg.models.spec.roof_shape.roof(RoofKind.GABLE, "roof")})})
    for wall, facade in zip(house_3d(gable, cfg)["walls"], gable.facades, strict=True):
        assert all(b["cls"] is not ElementClass.CORNICE for b in wall["relief"])
        for e in facade.elements:
            if e.cls is ElementClass.CORNICE:
                assert f'data-id="{e.id}"' in wall["svg"]
    flat = house_3d(_flat_roofed(sheet), cfg)
    out = cfg.viewer.house3d.relief_cls[ElementClass.CORNICE]
    xs = [x for x, _ in flat["corners"]]
    assert min(x for x, _ in flat["roof"]["flat"]) == pytest.approx(min(xs) - out)
    assert max(x for x, _ in flat["roof"]["flat"]) == pytest.approx(max(xs) + out)


def _gabled(sheet: FacadeSheet, cfg, roof_kind: str, main_kind: str = "plaster") -> FacadeSheet:
    """Дом под двускатной кровлей: кровля и стена — материалы данного вида, остальное как было."""
    kinds = {"roof": roof_kind, "main": main_kind}
    palette = [m.model_copy(update={"kind": kinds.get(m.id, m.kind), "color": None})
               if m.id in kinds else m for m in sheet.spec.materials]
    spec = sheet.spec.model_copy(update={
        "materials": palette, "roof": cfg.models.spec.roof_shape.roof(RoofKind.GABLE, "roof")})
    return sheet.model_copy(update={"spec": spec})


@pytest.mark.parametrize("kind", ["metal_tile", "shingle_roof", "ondulin", "metal_roof"])
def test_roof_comes_with_its_pattern_swatch(house, cfg, kind):
    """gf#353, хозяин 08.11: «красивые материалы, а в 3D я их не вижу». Кровля в 3D — рисунком
    вида кровли: дом отдаёт id материала кровли и ячейку рисунка (SVG и размер в метрах из
    `[patterns]`) — выкладывает её просмотр по скату."""
    data = house_3d(_gabled(house, cfg, kind), cfg)
    assert data["roof"]["material"] == "roof"
    swatch = data["swatches"]["roof"]
    tile = hatch.tile_m(cfg.library.patterns[kind])
    assert (swatch["width_m"], swatch["height_m"]) == tile
    assert f'id="hatch-{kind}-' in swatch["svg"]


def test_no_pattern_no_swatch_wall_above_eaves_keeps_the_wall_material(house, cfg):
    """Штукатурка и бетон без рисунка — ячейки нет, просмотр красит цветом; стена над карнизом
    (щипец) — материал main с рисунком, как стена под карнизом."""
    plain = house_3d(_gabled(house, cfg, "tile_roof"), cfg)
    assert plain["roof"]["material"] == "roof" and "roof" not in plain["swatches"]
    brick = house_3d(_gabled(house, cfg, "tile_roof", "brick_1_5"), cfg)
    assert brick["roof"]["wall_material"] == "main" and "main" in brick["swatches"]


def test_relief_of_patterned_material_knows_its_swatch(cfg):
    """Цоколь из камня — выступ с материалом, у которого рисунок есть: просмотр красит его
    ячейкой. Элемент, залитый цветом класса (у окна рисунка нет), материала не называет."""
    sheet = next(s for s in (build.sample(k, cfg).sheet for k in range(20))
                 if any(z.role is ZoneRole.PLINTH for f in s.facades for z in f.zones))
    plinth = next(z.material for f in sheet.facades for z in f.zones if z.role is ZoneRole.PLINTH)
    palette = [m.model_copy(update={"kind": "stone"}) if m.id == plinth else m
               for m in sheet.spec.materials]
    sheet = sheet.model_copy(update={"spec": sheet.spec.model_copy(update={"materials": palette})})
    data = house_3d(sheet, cfg)
    reliefs = [r for w in data["walls"] for r in w["relief"]]
    zones = [r for r in reliefs if r["role"] is ZoneRole.PLINTH]
    assert zones and all(r["material"] == plinth for r in zones)
    assert plinth in data["swatches"]
    assert all(r["material"] in data["swatches"] for r in zones)


def test_roof_data_carries_the_sheet_thickness(house, cfg):
    """3D берёт толщину кровли из настроек листа (gf#447): и для скатов, и для плоской плиты —
    в JS своей константы нет."""
    gabled = house.model_copy(update={"spec": house.spec.model_copy(update={
        "roof": cfg.models.spec.roof_shape.roof(RoofKind.GABLE, "roof")})})
    for sheet in (gabled, _flat_roofed(house)):
        assert house_3d(sheet, cfg)["roof"]["thickness_m"] == cfg.sheet.roof.thickness_m == 0.2


def _gable_window_house(low: bool = False) -> tuple[FacadeSheet, int]:
    """Г-дом одной высоты (из частей: `roof.roofline` пуст) со щипцом 4 м на карнизной стене 0 и
    окном в нём; low — ещё окно ниже карниза, оно в текстуре стены, а не во фронтоне."""
    sheet, _ = wing_house(L_HOUSE)
    k = 0
    gable = WallGable(side=k, x0_m=3.0, x1_m=7.0, pitch_deg=45.0)
    eaves = sheet.spec.eaves_m
    windows = [Element(id="g1", cls=ElementClass.WINDOW, x_m=4.7, y_m=eaves + 0.3, w_m=0.6,
                       h_m=0.6, floor=sheet.spec.floors + 1)]
    if low:
        windows.append(Element(id="w1", cls=ElementClass.WINDOW, x_m=1.0, y_m=1.0, w_m=1.0,
                               h_m=1.2, floor=1))
    facades = [f.model_copy(update={"elements": windows}) if i == k else f
               for i, f in enumerate(sheet.facades)]
    return sheet.model_copy(update={"wall_gables": [gable], "facades": facades}), k


def test_wall_with_gable_is_one_face_with_one_texture(cfg):
    """Сценарий «Стена и фронтон — одна грань»: у стены со щипцом в 3D силуэт — стена вместе с
    фронтоном, одна текстура (и стена, и фронтон, и окно во фронтоне, выше карниза); отдельной
    грани фронтона и стекла окна в крыше нет, а у других стен всё как было."""
    sheet, k = _gable_window_house(True)
    assert roof.roofline(sheet) is None and len(roof.gable_windows(sheet)) == 1
    data = house_3d(sheet, cfg)
    wall, eaves = data["walls"][k], sheet.spec.eaves_m
    assert max(y for _, y in wall["outline"]) == pytest.approx(eaves + 2.0)  # щипец 4 м, 45°
    assert wall["height_m"] == pytest.approx(eaves + 2.0)
    assert wall["svg"].count("<svg") == 1 and 'class="above-eaves"' in wall["svg"]
    assert 'data-id="w1"' in wall["svg"] and 'data-id="g1"' in wall["svg"]  # под карнизом и выше
    assert data["roof"]["windows"] == []
    assert data["roof"]["above"] == []  # у этого дома других стен над карнизом нет


@pytest.mark.parametrize(("house", "side"), [
    ("st-55603", 1), ("st-54617", 2), ("st-53372", 0)])
def test_wall_with_gable_is_one_face_on_real_houses(cfg, house, side):
    """Сценарий «Стена и фронтон — одна грань» (gf#472, сверка домов, датчик 7): карниз силуэта и
    основание фронтона у реального дома расходятся в последних знаках (5,65 и 5,6499999999999995 м):
    стена со щипцом всё равно одна грань, а не стена и фронтон кровлей отдельно."""
    sample, _ = manual.house(manual.read(Path("markup/stroim") / f"{house}.toml"), cfg.data.manual)
    assert side in _gable_walls(porch_roofs.settled(sample.sheet, cfg))

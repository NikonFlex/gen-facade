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
    OPENINGS,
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
    look = cfg.drawing.house3d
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
    look = cfg.drawing.house3d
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


def test_relief_is_not_drawn_twice(cfg):
    """gf#277: подоконник, карниз, козырёк и цоколь стоят выступом, а на текстуре стены их нет —
    иначе под углом видны оба со сдвигом. На листе фасадов они остаются."""
    look = cfg.drawing.house3d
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
    look, pen = cfg.drawing.house3d, pen_for(sheet, cfg)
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
            raised = [e for e in facade.elements if e.cls in cfg.drawing.house3d.relief_cls]
            got = [b for b in wall["relief"] if b["cls"] is not None]
            assert [b["cls"] for b in got] == [e.cls for e in raised]
            assert [b["role"] for b in wall["relief"] if b["cls"] is None] == [
                z.role for z in facade.zones if z.role in cfg.drawing.house3d.relief_role]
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
    assert cfg.drawing.house3d.riser_m == 0.17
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
    out = cfg.drawing.house3d.relief_cls[ElementClass.CORNICE]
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
    plain = house_3d(_gabled(house, cfg, "concrete"), cfg)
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


# --- Объём проёмов и кровли (gf#534) ---

def _main_material(sheet: FacadeSheet) -> str:
    """Материал основной отделки стены — по нему выбирается глубина откоса."""
    return next(z.material for f in sheet.facades for z in f.zones if z.role is ZoneRole.MAIN)


def _reclad(sheet: FacadeSheet, kind: str) -> FacadeSheet:
    """Дом, у которого основной материал стены — вида `kind` (кирпич, дерево, штукатурка…)."""
    main = _main_material(sheet)
    palette = [m.model_copy(update={"kind": kind, "color": None}) if m.id == main else m
               for m in sheet.spec.materials]
    return sheet.model_copy(update={"spec": sheet.spec.model_copy(update={"materials": palette})})


def test_reveal_depths_by_material_and_window_kind(cfg):
    """gf#534, ГОСТ 30971 / СП 50.13330: кирпич и камень — глубокий откос 0,14 м, штукатурка и
    бетон — 0,09 м, дерево и сайдинг — 0,04 м; панорамное, угловое и ленточное остекление —
    заподлицо 0,015 м, независимо от стены."""
    reveal = cfg.drawing.house3d.reveal_m
    assert reveal.kinds["brick"] == 0.14 and reveal.kinds["clinker"] == 0.14
    assert reveal.kinds["stone"] == 0.14
    assert reveal.kinds["plaster"] == 0.09 and reveal.kinds["concrete"] == 0.09
    assert reveal.kinds["wood"] == 0.04 and reveal.kinds["siding"] == 0.04
    assert reveal.default == 0.09 and reveal.flush == 0.015
    assert {VariantKind.PANORAMIC, VariantKind.CORNER, VariantKind.STRIP} == set(reveal.flush_kinds)
    for kind in (VariantKind.PANORAMIC, VariantKind.CORNER, VariantKind.STRIP):
        assert reveal.depth("brick", kind) == 0.015


def test_openings_follow_wall_material_and_window_kind(house, cfg):
    """Дом объёмом отдаёт проёмы с вырезом и глубиной откоса: у одного и того же окна она
    меняется вслед за видом материала стены, а панорамное стекло садится заподлицо."""
    reveal = cfg.drawing.house3d.reveal_m
    k, _, f, e = _one_window(house, cfg)
    for kind in ("brick", "plaster", "wood"):
        wall = house_3d(_reclad(house, kind), cfg)["walls"][k]
        found = next(o for o in wall["openings"] if o["x0"] == pytest.approx(e.x_m))
        assert found["reveal_m"] == reveal.kinds[kind]
        assert found["frame_m"] == cfg.drawing.house3d.frame_m
        assert len(found["outline"]) >= 4
    panoramic = f.model_copy(update={"elements": [
        x.model_copy(update={"variant": OpeningVariant(kind=VariantKind.PANORAMIC)})
        if x.id == e.id else x for x in f.elements]})
    facades = list(house.facades)
    facades[k] = panoramic
    sheet = _reclad(house.model_copy(update={"facades": facades}), "brick")
    wall = house_3d(sheet, cfg)["walls"][k]
    panoramic_opening = next(o for o in wall["openings"] if o["x0"] == pytest.approx(e.x_m))
    assert panoramic_opening["reveal_m"] == reveal.flush


def test_every_opening_is_a_hole_in_the_wall(house, cfg):
    """Их количество и контур — проёмы стены ниже её верха: окна, двери и ворота. Контур выреза
    лежит в пределах стены, стекло окна помечено `has_glass`."""
    data = house_3d(house, cfg)
    for wall, f in zip(data["walls"], house.facades, strict=True):
        below = [e for e in f.elements if e.cls in OPENINGS
                 and e.y_m + e.h_m <= wall["height_m"] + EPS]
        assert len(wall["openings"]) == len(below)
        for o in wall["openings"]:
            for x, y in o["outline"]:
                assert -EPS <= x <= wall["length_m"] + EPS
                assert -EPS <= y <= wall["height_m"] + EPS
        windows = [o for o in wall["openings"] if o["cls"] is ElementClass.WINDOW]
        assert all(o["has_glass"] for o in windows)


def test_trims_stand_out_and_leave_the_wall_texture(house, cfg):
    """Наличник и ставня — 3D-мешами наружу (наличник +2,5 см, ставня +3,5 см): их нет на
    текстуре стены, иначе под углом видны оба со сдвигом (как у выступов gf#277)."""
    k, _, f, e = _one_window(house, cfg)
    casing = Element(id="m_test", cls=ElementClass.MOLDING, parent=e.id,
                     x_m=e.x_m - 0.1, y_m=e.y_m, w_m=e.w_m + 0.2, h_m=e.h_m + 0.2)
    blind = Element(id="b_test", cls=ElementClass.BLIND, parent=e.id,
                    x_m=e.x_m - 0.8, y_m=e.y_m, w_m=0.5, h_m=e.h_m)
    trim = f.model_copy(update={"elements": [*f.elements, casing, blind]})
    spec = house.spec.model_copy(update={"trim": house.spec.trim.model_copy(
        update={"casing": "flat", "shutters": "panel"})})
    facades = list(house.facades)
    facades[k] = trim
    wall = house_3d(house.model_copy(update={"spec": spec, "facades": facades}), cfg)["walls"][k]
    got = {t["cls"]: t for t in wall["trims"]}
    assert got[ElementClass.MOLDING]["project_m"] == cfg.drawing.house3d.casing_out_m
    assert got[ElementClass.BLIND]["project_m"] == cfg.drawing.house3d.shutter_out_m
    assert got[ElementClass.MOLDING]["shape"] == "frame"
    assert got[ElementClass.BLIND]["shape"] == "panel"
    assert got[ElementClass.BLIND]["width_m"] == 0.0  # у створки ширина — от окна, не от вида
    assert 'data-id="m_test"' not in wall["svg"] and 'data-id="b_test"' not in wall["svg"]


def test_door_opening_carries_style_and_glass(house, cfg):
    """Дверь в проёме: вид полотна дома, филёнки и области стекла; фрамуга даёт стекло в 3D."""
    k = next(k for k, f in enumerate(house.facades)
             if any(e.cls is ElementClass.DOOR for e in f.elements))
    f = house.facades[k]
    door = next(e for e in f.elements if e.cls is ElementClass.DOOR)
    glassed = f.model_copy(update={"elements": [
        x.model_copy(update={"variant": OpeningVariant(kind=VariantKind.TRANSOM)})
        if x.id == door.id else x for x in f.elements]})
    facades = list(house.facades)
    facades[k] = glassed
    wall = house_3d(house.model_copy(update={"facades": facades}), cfg)["walls"][k]
    found = next(o for o in wall["openings"] if o["x0"] == pytest.approx(door.x_m))
    assert found["cls"] is ElementClass.DOOR
    assert found["door_style"] == house.spec.trim.door
    assert found["door"]["shape"] == cfg.derive.door[house.spec.trim.door].shape
    assert found["frame_color"] and found["door_color"]
    assert found["has_glass"] and found["glass"]


def test_roof_carries_boards_and_thickness(house, cfg):
    """Кровля с объёмом (gf#534): толщина пирога из листа и размеры лобовой доски и коньковой
    планки — из `[house3d]`, в JS своих чисел нет."""
    data = house_3d(_gabled(house, cfg, "metal_roof"), cfg)
    roof, look = data["roof"], cfg.drawing.house3d
    assert roof["thickness_m"] == cfg.sheet.roof.thickness_m
    assert (roof["fascia_m"], roof["fascia_depth_m"]) == (look.fascia_m, look.fascia_depth_m)
    assert (roof["ridge_w_m"], roof["ridge_h_m"]) == (look.ridge_w_m, look.ridge_h_m)
    assert roof["board_color"]


def test_sloped_window_casing_clipped_to_gable_outline(house, cfg):
    """gf#587: 3D-наличник скошенного окна во фронтоне отдаёт фигурный контур `outer`/`hole`,
    обрезанный по силуэту стены с фронтоном — верхний угол не торчит за скат крыши."""
    import shapely

    gabled = _gabled(house, cfg, "metal_roof")
    whole = _gable_walls(gabled)
    k = next(iter(whole))
    f = gabled.facades[k]
    eaves = gabled.spec.eaves_m
    # Окно `slope` на левом скате фронтона — верхний левый угол прямоугольника выше ската.
    w = Element(id="w_slope", cls=ElementClass.WINDOW,
                x_m=f.side.length_m * 0.22, y_m=eaves + 0.15, w_m=1.4, h_m=1.6,
                floor=gabled.spec.floors + 1, variant=OpeningVariant(kind=VariantKind.SLOPE))
    c = cfg.derive.casing["wide"].width_m
    m = Element(id="m_slope", cls=ElementClass.MOLDING, parent=w.id,
                x_m=w.x_m - c, y_m=w.y_m, w_m=w.w_m + 2 * c, h_m=w.h_m + c)
    spec = gabled.spec.model_copy(update={"trim": gabled.spec.trim.model_copy(
        update={"casing": "wide"})})
    facades = list(gabled.facades)
    facades[k] = f.model_copy(update={"elements": [*f.elements, w, m]})
    wall = house_3d(gabled.model_copy(update={"spec": spec, "facades": facades}), cfg)["walls"][k]
    casing_trim = next(t for t in wall["trims"] if t["cls"] is ElementClass.MOLDING)
    assert "outer" in casing_trim and "hole" in casing_trim
    assert len(casing_trim["outer"]) >= 3 and len(casing_trim["hole"]) >= 3
    wall_poly = shapely.Polygon(wall["outline"]).buffer(1e-4)
    for x, y in casing_trim["outer"]:
        assert wall_poly.contains(shapely.Point(x, y)), (x, y)


def test_arch_window_shutters_carry_curved_outer_contour(house, cfg):
    """Ставни арочного окна в 3D несут дугообразный контур `outer` (у петли — пята арки,
    у свободного края — верх арки), а у обычного прямоугольного окна `outer` отсутствует."""
    f = house.facades[0]
    w_arch = Element(id="w_arch", cls=ElementClass.WINDOW,
                     x_m=2.0, y_m=1.0, w_m=1.5, h_m=1.7,
                     floor=1, variant=OpeningVariant(kind=VariantKind.ARCH))
    b_left = Element(id="b_left", cls=ElementClass.BLIND, parent=w_arch.id,
                     x_m=1.25, y_m=1.0, w_m=0.75, h_m=1.7, floor=1)
    b_right = Element(id="b_right", cls=ElementClass.BLIND, parent=w_arch.id,
                      x_m=3.5, y_m=1.0, w_m=0.75, h_m=1.7, floor=1)
    w_rect = Element(id="w_rect", cls=ElementClass.WINDOW,
                     x_m=6.0, y_m=1.0, w_m=1.2, h_m=1.5,
                     floor=1, variant=OpeningVariant(kind=VariantKind.REGULAR))
    b_rect = Element(id="b_rect", cls=ElementClass.BLIND, parent=w_rect.id,
                     x_m=5.4, y_m=1.0, w_m=0.6, h_m=1.5, floor=1)
    spec = house.spec.model_copy(update={"trim": house.spec.trim.model_copy(
        update={"shutters": "panel"})})
    facades = list(house.facades)
    elems = [*f.elements, w_arch, b_left, b_right, w_rect, b_rect]
    facades[0] = f.model_copy(update={"elements": elems})
    wall = house_3d(house.model_copy(update={"spec": spec, "facades": facades}), cfg)["walls"][0]
    blinds = [t for t in wall["trims"] if t["cls"] is ElementClass.BLIND]
    left_t = next(t for t in blinds if t["x0"] == pytest.approx(1.25))
    right_t = next(t for t in blinds if t["x0"] == pytest.approx(3.5))
    rect_t = next(t for t in blinds if t["x0"] == pytest.approx(5.4))

    spring = w_arch.y_m + w_arch.h_m - min(w_arch.h_m, w_arch.w_m / 2)
    top = w_arch.y_m + w_arch.h_m
    assert "outer" in left_t and len(left_t["outer"]) > 4
    assert "outer" in right_t and len(right_t["outer"]) > 4
    assert "outer" not in rect_t
    # У левой створки петля справа (x1=2.0, spring), у правой — слева (x0=3.5, spring).
    assert max(y for x, y in left_t["outer"] if abs(x - 2.0) < 1e-4) == pytest.approx(spring)
    assert max(y for x, y in left_t["outer"] if abs(x - 1.25) < 1e-4) == pytest.approx(top)
    assert max(y for x, y in right_t["outer"] if abs(x - 3.5) < 1e-4) == pytest.approx(spring)
    assert max(y for x, y in right_t["outer"] if abs(x - 4.25) < 1e-4) == pytest.approx(top)

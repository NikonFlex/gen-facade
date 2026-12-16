"""Дом из частей разной высоты (gf#322, `facade: Части дома`): крылья контура на шаге 2, участки и
ступенчатый силуэт на шаге 3, раскладка участков моделью на шаге 4, углы на стыках частей."""

import math
from xml.etree import ElementTree

import pytest
import shapely
from sheets import with_foreign_parts
from simple_house import L_SHAPE, SIMPLE, U_SHAPE

from genfacade import config, parts, pipeline, roof
from genfacade.datasets import manual
from genfacade.models import stub
from genfacade.plan.preprocess import preprocess
from genfacade.plan.wings import wings
from genfacade.render.house3d import house_3d
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FacadeSheet,
    Facing,
    FixedField,
    MaterialZone,
    Mode,
    Opening,
    OpeningKind,
    PaletteRole,
    Rect,
    Refusal,
    Roof,
    RoofKind,
    Rule,
    SideFacade,
    ZoneRole,
)
from genfacade.validate import errors, validate

CFG = config.load()
TWO_PARTS = "A two-storey house with a single-storey wing."
# лист простого дома до gf#322 (и стиль окна по виду, gf#319)
GOLDEN = SIMPLE.parents[1] / "golden" / "simple_house_sheet.svg"


# Г из simple_house.svg с вырезом 2,05 × 2 м (стенка 880–895 px): стык частей правее входа
# (в L_SHAPE он на входе).
L_PARTS = (
    (L_SHAPE[0][0],
     '<rect x="800" y="100" width="95" height="15" fill="#000000" />'
     '<rect x="880" y="100" width="15" height="215" fill="#000000" />'
     '<rect x="880" y="300" width="220" height="15" fill="#000000" />'),
    *L_SHAPE[1:],
)


def l_plan(replacements=L_PARTS):
    text = SIMPLE.read_text()
    for old, new in replacements:
        text = text.replace(old, new)
    return preprocess(text, Mode.WITH_OPENINGS, CFG.plan)


# Правило частей генерации без крыши пристройки: у всех частей крыша дома — так заданы требования
# крыши частей (gf#322, gf#412); своя крыша пристройки — `test_part_roofs.py` (gf#431)
HOUSE_ROOF = CFG.plan.parts.model_copy(update={"annex_shed": False})


def bare(text: str = TWO_PARTS, replacements=L_PARTS) -> FacadeSheet:
    return pipeline.walls(stub.spec_model(text, CFG.models.spec), l_plan(replacements),
                          HOUSE_ROOF)


_CLASS = {OpeningKind.WINDOW: ElementClass.WINDOW, OpeningKind.DOOR: ElementClass.DOOR,
          OpeningKind.ENTRANCE: ElementClass.DOOR}


def plain_wall(wall: SideFacade, ctx: stub.LayoutContext) -> SideFacade:
    """Ответ «модели» без обучения: окно посередине, цоколь, основная отделка, карниз — для теста
    сборки участков в дом. Параметры стены — её части: ctx.spec."""
    spec, length = ctx.spec, wall.side.length_m
    materials = {m.id: m.id for m in spec.materials}
    planned = [Element(id=f"o{k}", cls=_CLASS[o.kind], x_m=o.x_m, w_m=o.width_m, floor=1,
                       y_m=spec.plinth_m + (0 if o.kind is not OpeningKind.WINDOW else 0.9),
                       h_m=2.0 if o.kind is not OpeningKind.WINDOW else 1.2,
                       fixed=[FixedField.X, FixedField.W])
               for k, o in enumerate(wall.side.openings)]
    window = Element(id="w1", cls=ElementClass.WINDOW, x_m=length / 2 - 0.6,
                     y_m=spec.plinth_m + 0.9, w_m=1.2, h_m=1.2, floor=1)
    cornice = Element(id="c1", cls=ElementClass.CORNICE, x_m=0.0, y_m=spec.eaves_m - 0.2,
                      w_m=length, h_m=0.2, floor=spec.floors)
    zones = [MaterialZone.rect(ZoneRole.PLINTH, materials["plinth"], (0, 0, length, spec.plinth_m)),
             MaterialZone.rect(ZoneRole.MAIN, materials["main"],
                               (0, spec.plinth_m, length, spec.eaves_m))]
    return wall.model_copy(update={"elements": [*(planned or [window]), cornice],
                                    "zones": zones})


@pytest.fixture
def plain_model(monkeypatch):
    monkeypatch.setattr(pipeline, "trained_model", lambda settings: None)
    monkeypatch.setattr(stub, "layout_all", lambda sheet, ctx: sheet.model_copy(update={
        "facades": [plain_wall(f, ctx) for f in sheet.facades]}))


def laid_out(cfg=CFG) -> pipeline.Checked:
    req = pipeline.PlanRun(plan="l", text=TWO_PARTS)
    return pipeline.layout(bare(), req, cfg)


def south_wall(sheet: FacadeSheet | None = None):
    """Южная стена собранного дома и её участок нижней части: лист, стена, участок."""
    sheet = sheet or laid_out().sheet
    south = sheet.facades[0]
    return sheet, south, next(r for r in south.runs if r.floors == 1)


def heights_at(f: SideFacade, x: float) -> tuple[float, float]:
    """Низ и верх силуэта стены на вертикали x (ступень даёт две высоты — берём верх правее)."""
    ys = [y for px, y in f.silhouette if abs(px - x) <= EPS]
    return min(ys), max(ys)


# ——— шаг 2: крылья контура ———


def test_rectangle_is_one_part():
    assert l_plan(()).wings == []


def test_wing_is_cut_by_lines_into_parts_of_one_height():
    """Разрез крыла линией (gf#460): крыло одной высоты режется по линиям x = c и y = c на части
    под разными крышами; линия у края крыла не режет, близкие линии — одна (gf#422)."""
    box = Rect(x0_m=0.0, y0_m=0.0, x1_m=8.0, y1_m=12.0)
    pieces = parts.cut(box, [(True, 3.0), (False, 9.0)], 0.1)
    assert [(p.x0_m, p.y0_m, p.x1_m, p.y1_m) for p in pieces] == [
        (0.0, 0.0, 3.0, 9.0), (0.0, 9.0, 3.0, 12.0),
        (3.0, 0.0, 8.0, 9.0), (3.0, 9.0, 8.0, 12.0)]
    assert parts.cut(box, [(True, 0.05), (False, 12.0)], 0.1) == [box]
    assert len(parts.cut(box, [(True, 4.0), (True, 4.05)], 0.1)) == 2


def test_l_shape_splits_into_two_wings_main_whole():
    """Г режется двумя способами; основной объём остаётся целым — самое большое крыло больше."""
    plan = l_plan()
    areas = sorted((w.x1_m - w.x0_m) * (w.y1_m - w.y0_m) for w in plan.wings)
    assert len(plan.wings) == 2 and areas[1] > areas[0]
    assert sum(areas) == pytest.approx(10 * 5 - 2.05 * 2)  # контур: крылья его покрывают


def test_u_shape_splits_into_three_wings():
    assert len(l_plan(U_SHAPE).wings) == 3


# Контур дома ffh-mae из разметки: углы с хвостами float (2,7432000000000007; 1,8491199999999992).
NOISY = [(0.0, 6.726), (8.534400000000003, 6.726), (8.534400000000003, 4.321386666666667),
         (10.306, 4.321386666666667), (10.306, 1.84912), (5.791200000000001, 1.84912),
         (5.791200000000001, 0.0), (2.7432000000000007, 0.0),
         (2.7432000000000007, 1.8491199999999992), (0.0, 1.8491199999999992)]


# Т из дома random-annex-1: блок 10,75 × 7,55 и пристройка 4,8 × 3,6 посреди фронтальной стены;
# полоса блока правее пристройки уже 2,29 м (gf#322)
ANNEX = SIMPLE.parent / "contours" / "annex_house.svg"
ANNEX_OUTLINE = [(1, 4.6), (4.85, 4.6), (4.85, 1), (9.65, 1), (9.65, 4.6), (11.75, 4.6),
                 (11.75, 12.15), (1, 12.15)]
ANNEX_TEXT = "A two-storey house, shed roof."


def annex_sheet(text: str = ANNEX_TEXT) -> FacadeSheet:
    plan = preprocess(ANNEX.read_text(), Mode.WITH_OPENINGS, CFG.plan)
    return pipeline.walls(stub.spec_model(text, CFG.models.spec), plan, CFG.plan.parts)


def test_annex_in_middle_of_wall_does_not_cut_off_a_strip():
    """Пристройка посреди стены: два крыла — блок целиком и пристройка, без полосы сбоку блока."""
    found = wings(ANNEX_OUTLINE)
    sizes = sorted((w.x1_m - w.x0_m, w.y1_m - w.y0_m) for w in found)
    assert sizes == [pytest.approx((4.8, 3.6)), pytest.approx((10.75, 7.55))]


def test_annex_house_has_main_cornice_and_lower_annex_without_strip():
    levels = parts.levels(stub.spec_model(ANNEX_TEXT, CFG.models.spec),
                          preprocess(ANNEX.read_text(), Mode.WITH_OPENINGS, CFG.plan),
                          CFG.plan.parts)
    spec = stub.spec_model(ANNEX_TEXT, CFG.models.spec)
    assert len(levels) == 2
    main, annex = sorted(levels, key=lambda lv: -lv.eaves_m)
    assert main.eaves_m == pytest.approx(spec.eaves_m) and annex.eaves_m < main.eaves_m


def test_annex_house_roof_has_two_parts():
    assert len(roof.roofs(annex_sheet()).parts) == 2


def test_shed_annex_rises_to_wall_of_higher_part():
    """Односкатная пристройка: низ у свободного края, высокая сторона — у стены главного блока."""
    house = roof.roofs(annex_sheet())
    block, annex = sorted(house.parts, key=lambda p: -p.eaves)
    (slope,) = annex.slopes
    by_wall = sorted(annex.corners, key=lambda c: shapely.Point(c).distance(
        shapely.Polygon(block.corners)))
    assert slope.depth(by_wall[0]) == pytest.approx(3.6)  # у стены блока — самая высокая
    assert slope.depth(by_wall[-1]) == pytest.approx(0.0)  # карниз — у свободного края


def test_wings_of_contour_with_float_noise():
    """Хвосты float в углах не мешают разрезу: три крыла, они покрывают контур."""
    found = wings(NOISY)
    assert len(found) == 3
    assert sum((w.x1_m - w.x0_m) * (w.y1_m - w.y0_m) for w in found) == pytest.approx(
        shapely.Polygon(NOISY).area)


def test_wings_are_deterministic():
    outline = l_plan().outline
    assert wings(outline) == wings(outline)


# ——— шаг 3: участки и силуэт ———


def test_wall_between_parts_has_stepped_silhouette():
    """Южная стена Г: слева двухэтажное крыло, справа одноэтажное — силуэт ступенью, а не
    прямоугольником до карниза главной части."""
    sheet = bare()
    south = sheet.facades[0]
    high, low = sheet.spec.eaves_m, sheet.spec.floor_levels()[1]
    assert [(r.floors, r.eaves_m) for r in south.runs] == [(2, high), (1, low)]
    step = south.runs[0].x1_m
    assert south.silhouette == [(0, 0), (south.side.length_m, 0), (south.side.length_m, low),
                                (step, low), (step, high), (0, high)]


def test_wall_of_one_part_stays_rectangle():
    sheet = bare()
    for f in sheet.facades[1:]:
        assert len(f.silhouette) == 4 and len(f.runs) == 1


def test_same_height_parts_give_no_steps():
    """Крылья одной высоты — прежний дом: участков нет, стена прямоугольная."""
    one = bare("A one-storey house.")
    assert not parts.stepped(one)
    assert all(len(f.silhouette) == 4 for f in one.facades)


def test_rule_lowers_smaller_wing_without_words():
    """Текст молчит — меньшее крыло ниже на этаж (config/plan.toml, [parts])."""
    sheet = bare("A two-storey house.")
    assert sorted({r.floors for f in sheet.facades for r in f.runs}) == [1, 2]


def test_narrow_projection_stays_at_main_height():
    """Выступ уже `wing_min_m` — эркер, а не крыло: на высоте главной части."""
    rule = CFG.plan.parts.model_copy(update={"wing_min_m": 3.5})
    spec = stub.spec_model(TWO_PARTS, CFG.models.spec)
    assert not parts.stepped(pipeline.walls(spec, l_plan(), rule))


def test_house_without_rule_and_words_has_no_steps():
    """Конвейер без правила и без слов (синтетика, разметка) дом не ступенит."""
    spec = stub.spec_model("A two-storey house.", CFG.models.spec)
    assert not parts.stepped(pipeline.walls(spec, l_plan()))


def test_floor_words_do_not_read_the_wing():
    """«Одноэтажное крыло» не делает одноэтажным весь дом."""
    spec = stub.spec_model("A single-storey wing on a two-storey house", CFG.models.spec)
    assert (spec.floors, spec.wing_floors) == (2, 1)


# ——— углы и стыки частей ———


def corner_heights(sheet: FacadeSheet):
    """Для каждого угла i+1: верх левой стены i и правой стены i+1 у угла."""
    fs = sheet.facades
    return [(heights_at(a, 0.0)[1], heights_at(b, b.side.length_m)[1])
            for a, b in zip(fs, fs[1:] + fs[:1], strict=True)]


def test_corners_of_one_part_meet():
    """Угол двух стен одной части: высоты равны по построению; стык частей — нижняя стена у
    верхней, их высоты — этажность своих частей."""
    sheet = bare()
    for (ha, hb), (a, b) in zip(corner_heights(sheet), zip(sheet.facades, sheet.facades[1:]
                                                           + sheet.facades[:1], strict=True),
                                strict=True):
        pa, pb = a.runs[0], b.runs[-1]
        if pa.part == pb.part:
            assert ha == hb == pa.eaves_m
        else:
            assert (ha, hb) == (pa.eaves_m, pb.eaves_m)
    assert not [v for v in validate(sheet, CFG.checks) if v.rule is Rule.CORNER]


def test_wall_end_not_matching_its_part_is_a_corner_error():
    """Край стены поднят над карнизом её части — с соседней стеной той же части не сходится."""
    sheet = bare()
    east = sheet.facades[3]  # стена главной части: поднимаем её правый край — угол с севером
    length = east.side.length_m
    tall = [(x, y + 1.0 if y > 1 and x == length else y) for x, y in east.silhouette]
    broken = sheet.model_copy(update={"facades": [
        f if f is not east else f.model_copy(update={"silhouette": tall}) for f in sheet.facades]})
    assert [v.rule for v in validate(broken, CFG.checks) if v.rule is Rule.CORNER]


# ——— шаг 4–5: участки как стены ———


def test_each_part_gets_its_own_wall_for_the_model(plain_model):
    """Модель видит участок как стену с параметрами своей части; ответы собираются на стену дома."""
    made = laid_out()
    sheet = made.sheet
    south = sheet.facades[0]
    assert {e.id for e in south.elements if e.cls is ElementClass.WINDOW} == {"r0_o0", "r1_w1"}
    low = next(r for r in south.runs if r.floors == 1)
    window = next(e for e in south.elements if e.id == "r1_w1")
    assert window.x_m >= low.x0_m - EPS and window.x_m + window.w_m <= low.x1_m + EPS


def test_cornice_of_part_is_one_on_all_its_sides(plain_model):
    """Карниз части — на одной отметке на всех её сторонах: верх карниза = карниз части."""
    sheet = laid_out().sheet
    tops = {}
    for f in sheet.facades:
        for c in (e for e in f.elements if e.cls is ElementClass.CORNICE):
            middle = c.x_m + c.w_m / 2
            run = next(r for r in f.runs if r.x0_m <= middle <= r.x1_m)
            tops.setdefault(run.part, set()).add(round(c.y_m + c.h_m, 6))
            assert math.isclose(c.y_m + c.h_m, run.eaves_m, abs_tol=EPS)
    assert {p: len(t) for p, t in tops.items()} == {0: 1, 1: 1}
    assert len({max(t) for t in tops.values()}) == 2  # у частей карнизы разные


def test_laid_out_house_has_no_errors_and_steps_on_sheet(plain_model):
    made = laid_out()
    assert not errors(made.violations), made.violations
    svg = sheet_svg(made.sheet, CFG)
    assert svg.startswith("<svg")


def test_window_wider_than_its_part_is_outside(plain_model):
    """Элемент низкой части выше её карниза — вне силуэта стены (проверка по сборке дома)."""
    sheet, south, low = south_wall()
    tall = Element(id="x", cls=ElementClass.WINDOW, x_m=low.x0_m + 0.2, y_m=3.0, w_m=0.8, h_m=1.5,
                   floor=1)
    broken = sheet.model_copy(update={"facades": [
        south.model_copy(update={"elements": [*south.elements, tall]}), *sheet.facades[1:]]})
    assert Rule.OUTSIDE in {v.rule for v in validate(broken, CFG.checks)}


def with_south(sheet: FacadeSheet, **update) -> FacadeSheet:
    south = sheet.facades[0].model_copy(update=update)
    return sheet.model_copy(update={"facades": [south, *sheet.facades[1:]]})


def test_zone_ending_at_part_boundary_is_anchored(plain_model):
    """Акцент, что кончается там, где кончается часть дома, — не обрыв отделки посреди стены."""
    sheet = laid_out().sheet
    south = sheet.facades[0]
    edge = south.runs[0].x1_m
    accent = MaterialZone.rect(ZoneRole.ACCENT, "accent", (0.0, 0.6, edge, 1.4))
    far = [e for e in south.elements if e.cls is ElementClass.WINDOW]  # без двери у границы частей
    found = validate(with_south(sheet, zones=[*south.zones, accent], elements=far), CFG.checks)
    assert not [v for v in found if v.rule is Rule.FINISH]


def straddling(width: float, x: float = 7.0) -> FacadeSheet:
    """Дом, у которого на южной стене проём плана лежит через границу частей (x = 7,95 м)."""
    sheet = bare()
    south = sheet.facades[0]
    opening = Opening(kind=OpeningKind.WINDOW, x_m=x, width_m=width)
    side = south.side.model_copy(update={"openings": [opening], "has_entrance": False})
    return sheet.model_copy(update={"facades": [south.model_copy(update={"side": side}),
                                                *sheet.facades[1:]]})


def test_opening_on_part_boundary_goes_to_part_with_bigger_share(plain_model):
    """Проём 1,5 м с x = 7: 0,95 м у главной части, 0,55 м — у нижней; он отдан главной, обрезан
    по её краю, и конвейер не бракует план (`facade: Части дома`)."""
    sheet = straddling(1.5)
    subs = parts.sub_sheets(sheet)
    (high, _), (low, _) = (subs[n] for n in sorted(subs, reverse=True))
    assert [(o.x_m, o.width_m) for o in high.facades[0].side.openings] == [
        (pytest.approx(7.0), pytest.approx(0.95))]
    assert not low.facades[0].side.openings
    made = pipeline.layout(sheet, pipeline.PlanRun(plan="l", text=TWO_PARTS), CFG)
    assert Rule.PLAN_OPENING not in {v.rule for v in made.violations}
    window = next(e for e in made.sheet.facades[0].elements if e.x_m == pytest.approx(7.0))
    assert window.w_m == pytest.approx(0.95)


def test_opening_with_bigger_share_in_lower_part_goes_there(plain_model):
    """Проём 1,5 м с x = 7,5: 0,45 м у главной, 1,05 м — у нижней: отдан нижней."""
    sheet = straddling(1.5, 7.5)
    subs = parts.sub_sheets(sheet)
    low = subs[min(subs)][0]
    assert [(o.x_m, o.width_m) for o in low.facades[0].side.openings] == [
        (pytest.approx(0.0), pytest.approx(1.05))]


def test_window_heads_are_compared_within_a_part(plain_model):
    """Верх окон первого этажа у главной и нижней частей — разный (каждая часть держит свою
    линию), предупреждение «верх на разной высоте» — только внутри части."""
    sheet, south, low = south_wall()
    high = [e for e in south.elements if e.cls is ElementClass.WINDOW and e.x_m < low.x0_m]
    other = [e for e in south.elements if e.cls is ElementClass.WINDOW and e.x_m >= low.x0_m]
    raised = [e.model_copy(update={"y_m": e.y_m + 0.3}) for e in other]
    mixed = with_south(sheet, elements=[e for e in south.elements if e not in other] + raised)
    assert Rule.FLOOR_ALIGN not in {v.rule for v in validate(mixed, CFG.checks)}
    same = [high[0].model_copy(update={"id": "z", "x_m": high[0].x_m + 1.3, "y_m": 2.4})]
    again = with_south(sheet, elements=[*south.elements, *same])
    assert Rule.FLOOR_ALIGN in {v.rule for v in validate(again, CFG.checks)}


# ——— 3D ———


def in_3d(made: pipeline.Checked):
    """Дом объёмом: собранный дом, его данные для просмотра, карниз высокой и нижней частей."""
    high, low = (r.eaves_m for r in made.sheet.facades[0].runs)
    return made, house_3d(made.sheet, CFG), high, low


def test_house_3d_walls_and_roof_follow_parts(plain_model):
    """В 3D стена — до верха своей высокой части, над нижней частью текстура прозрачна, плита
    кровли — над каждой частью на её карнизе."""
    made, data, high, low = in_3d(laid_out())
    # у стены с фронтоном (скатная крыша частей) грань — вместе с фронтоном, выше карниза части
    heights = [w["height_m"] for w in data["walls"]]
    assert all(h >= want - 1e-9 for h, want in zip(heights, [high] * 4 + [low] * 2, strict=True))
    assert heights[0] == high and heights[5] == low
    assert 'class="background"' not in data["walls"][0]["svg"]
    plain = [w for w in data["walls"] if len(w["outline"]) == 4]  # без ступени и фронтона
    assert plain and all('class="background"' in w["svg"] for w in plain)
    assert not data["roof"].get("slabs")  # скатная крыша (по умолчанию двускатная) — скаты частей
    tops = sorted({round(z, 3) for face in data["roof"]["faces"] for _, _, z in face})
    assert low - 0.5 < min(tops) <= low and max(tops) > high  # свес опускает кромку ниже карниза


def test_flat_roof_of_parts_is_slab_per_part(plain_model):
    """Плоская крыша дома из частей — плита над каждой частью на её карнизе, как до скатов."""
    flat = TWO_PARTS + " Flat roof."
    made = pipeline.layout(bare(flat), pipeline.PlanRun(plan="l", text=flat), CFG)
    _, data, high, low = in_3d(made)
    assert sorted(s["height_m"] for s in data["roof"]["slabs"]) == [low, high]
    assert "material" in data["roof"] and "wall_material" in data["roof"]  # рисунок кровли (gf#353)


def test_gable_roof_of_parts_keeps_materials(plain_model):
    """Скаты частей (gf#322) выкладываются рисунком материала, как скаты обычной крыши (gf#353)."""
    made = pipeline.layout(bare(GABLE), pipeline.PlanRun(plan="l", text=GABLE), CFG)
    _, data, _, _ = in_3d(made)
    roof_part = data["roof"]
    assert roof_part["faces"] and {"material", "wall_material"} <= roof_part.keys()
    assert roof_part["material"] in data["swatches"] or roof_part["material"] is None


# ——— скаты над частями (gf#322) ———


GABLE = TWO_PARTS + " Gable roof."


def gable_house() -> tuple[FacadeSheet, roof.HouseRoof]:
    sheet = bare(GABLE)
    return sheet, roof.roofs(sheet)


def test_each_part_has_its_own_slopes_at_its_own_eaves():
    """Г-дом 2 и 1 этаж: у каждой части скаты от её карниза; конёк нижней — ниже карниза верхней."""
    sheet, house = gable_house()
    main, wing = house.parts
    assert (main.eaves, wing.eaves) == (pytest.approx(6.0), pytest.approx(3.25))
    assert main.slopes and wing.slopes
    ridge = {k: max(z for _, face in roof.faces(line) for _, _, z in face)
             for k, line in enumerate(house.parts)}
    assert ridge[0] > main.eaves and ridge[1] > wing.eaves
    assert ridge[1] < main.eaves  # конёк нижней части ниже карниза верхней


def with_roofs(sheet: FacadeSheet, *roofs: Roof) -> FacadeSheet:
    """Лист с крышей каждой части — через проверку схемы, как его читает модуль."""
    return FacadeSheet.model_validate(sheet.model_copy(update={"roofs": list(roofs)}).model_dump())


def test_lower_part_with_its_own_shed_roof():
    """`facade: Крыша над частями дома`, «Пристройка под односкатной крышей»: у крыла 2,05 × 3 м
    односкатная 14° низом на восток — один скат от 3,25 м у восточной стены до 3,25 + 2,05 · tg 14°
    у стены верхней, щипцов нет; верхняя — двускатная, как у дома."""
    sheet = bare(GABLE)
    house_roof = sheet.spec.roof
    shed = Roof(kind=RoofKind.SHED, pitch_deg=14.0, overhang_m=house_roof.overhang_m,
                material=house_roof.material, down_to=Facing.X_PLUS)
    sheet = with_roofs(sheet, house_roof, shed)
    main, wing = roof.roofs(sheet).parts
    assert [s.inward for s in wing.slopes] == [(-1.0, 0.0)]
    west, east = min(x for x, _ in wing.corners), max(x for x, _ in wing.corners)
    y = sum(y for _, y in wing.corners) / 4
    assert wing.height((east, y)) == pytest.approx(3.25)
    assert wing.height((west, y)) == pytest.approx(3.25 + 2.05 * math.tan(math.radians(14.0)))
    assert len(main.slopes) == 2 and main.rise == pytest.approx(
        math.tan(math.radians(house_roof.pitch_deg)))
    east_side = next(k for k, f in enumerate(sheet.facades)
                     if f.side.length_m == pytest.approx(3.0))
    assert east_side in roof.eave_walls(sheet)  # низ ската — карниз, а не щипец
    south = shed.model_copy(update={"down_to": Facing.Y_MINUS})  # не то, что дало бы правило
    _, wing = roof.roofs(with_roofs(sheet, house_roof, south)).parts
    assert [s.inward for s in wing.slopes] == [(0.0, 1.0)]


def test_part_roofs_match_parts_and_share_the_cover():
    sheet = bare(GABLE)
    with pytest.raises(ValueError, match="крыш частей 1, а крыльев 2"):
        with_roofs(sheet, sheet.spec.roof)
    other = sheet.spec.roof.model_copy(update={"material": None})
    with pytest.raises(ValueError, match="покрытие крыши части"):
        with_roofs(sheet, sheet.spec.roof, other)


def test_roof_of_lower_part_ends_at_wall_of_higher():
    """Кровля нижней части не заходит за стену верхней: ни одна её точка не над крылом верхней."""
    _, house = gable_house()
    main = shapely.Polygon(house.parts[0].corners)
    wing_faces = roof.faces(house.parts[1], roof._area(house, 1))
    assert wing_faces
    for _, face in wing_faces:
        assert shapely.Polygon([(x, y) for x, y, _ in face]).intersection(main).area < EPS


def test_roofs_of_parts_are_whole_and_lower_goes_under_overhang():
    """Одна крыша (gf#412): ни одну крышу свес другой не режет — у каждой части кровля целая (крыло
    со свесом по контуру); где свес верхней нависает над нижней крышей, нижняя ниже его кромки."""
    for text in (GABLE, TWO_PARTS + " Hip roof."):
        house = roof.roofs(bare(text))
        high, low = sorted(range(len(house.parts)), key=lambda k: -house.parts[k].eaves)[:2]
        shapes = []
        for k, line in enumerate(house.parts):
            union = shapely.unary_union([shapely.Polygon([(x, y) for x, y, _ in face])
                                         for _, face in roof.faces(line, roof._area(house, k))])
            whole = line.outline()  # каждая сторона — на свой свес (gf#451)
            if k == low:  # нижняя обрывается на стене верхней и на линии общей стены (gf#431)
                top = shapely.Polygon(house.parts[high].corners)
                whole = whole.difference(top).difference(
                    roof._past_shared_wall(shapely.Polygon(line.corners), top, line.reach))
            assert whole.symmetric_difference(union).area < EPS  # без вырезов свесом соседа
            shapes.append(union)
        both = shapes[high].intersection(shapes[low])
        assert both.area > EPS  # свес верхней действительно над нижней
        for g in getattr(both, "geoms", [both]):
            x, y = g.representative_point().coords[0]
            assert house.parts[low].height((x, y)) < house.parts[high].height((x, y))


def test_junction_is_on_wall_of_higher_part():
    """Примыкание — на стене верхней части: линия кровли нижней на её плоскости, а выше — стена."""
    sheet, house = gable_house()
    (joint,) = roof.joints(house)
    wall_x = house.parts[0].corners[1][0]  # восточная грань главного крыла
    assert {round(x, 6) for x, _, _ in joint.seam} == {round(wall_x, 6)}
    assert joint.normal == pytest.approx((1.0, 0.0))
    assert min(z for w in joint.walls for _, _, z in w) >= house.parts[1].eaves - EPS
    assert max(z for w in joint.walls for _, _, z in w) > house.parts[0].eaves  # щипец главной
    east = next(k for k, f in enumerate(sheet.facades) if f.side.length_m == pytest.approx(3.0))
    svg = sheet_svg(sheet, CFG)
    assert svg.count('class="outline joint"') == 1
    root = ElementTree.fromstring(svg)
    card = next(g for g in root.iter() if g.get("class") == "view"
                and any(s.get("data-side") == str(east) for s in g.findall("{*}g")))
    assert card.findall(".//{*}polyline[@class='outline joint']")
    assert card.findall(".//{*}polygon[@class='above-eaves']")
    assert joint_over_wall(card, east, sheet.facades[east].side.length_m)


def joint_over_wall(card: ElementTree.Element, side: int, length: float) -> bool:
    """Линия примыкания идёт над местом стены side на карточке вида: x линии — в её пролёте."""
    group = next(g for g in card.findall("{*}g") if g.get("data-side") == str(side))
    origin = transform_shift(next(g for g in card.findall("{*}g")
                                  if g.get("class") == "facade-top"))
    left = transform_shift(group) - origin
    joint = card.find(".//{*}polyline[@class='outline joint']")
    xs = [float(p.split(",")[0]) for p in joint.get("points").split()]
    return min(xs) >= left - EPS and max(xs) <= left + length + EPS


def transform_shift(group: ElementTree.Element) -> float:
    """Сдвиг группы по x из её `translate(x,y)`."""
    return float(group.get("transform").split("translate(")[1].split(",")[0])


def test_stepped_house_with_pitched_roof_has_no_roof_flat_warning():
    sheet, _ = gable_house()
    assert Rule.ROOF_FLAT not in {v.rule for v in validate(sheet, CFG.checks)}
    flat = bare(TWO_PARTS + " Flat roof.")
    assert Rule.ROOF_FLAT not in {v.rule for v in validate(flat, CFG.checks)}  # плоская — нечего


def test_hip_roof_of_each_part_rises_to_its_own_ridge():
    sheet = bare(TWO_PARTS + " Hip roof.")
    house = roof.roofs(sheet)
    # у нижней части скат не идёт от стены верхней
    assert len(house.parts[0].slopes) == 4 and len(house.parts[1].slopes) == 3
    assert max(z for face in roof.house_faces(house) for _, _, z in face) > house.parts[0].eaves


def test_jog_narrower_than_overhang_has_no_roof_of_its_own():
    """Уступ контура уже свеса (у разметки — шум в сантиметры) крышу не несёт: он под соседними."""
    sheet, house = gable_house()
    jog = Rect(x0_m=0.0, y0_m=0.0, x1_m=5.0, y1_m=house.parts[0].overhang - 0.1)
    line = roof._part_line(sheet, house.spans, 0, roof.Wing(jog, 3.0, []))
    assert not line.slopes and line.height((1.0, 0.1)) == pytest.approx(3.0)
    wide = roof.Wing(Rect(x0_m=0.0, y0_m=0.0, x1_m=5.0, y1_m=2.0), 3.0, [])
    assert roof._part_line(sheet, house.spans, 0, wide).slopes


def test_roof_view_hides_part_behind_nearer_wall():
    """С севера крыша крыла за главным не видна ниже карниза главного: на листе нет её скатов."""
    sheet, house = gable_house()
    north = next(k for k, f in enumerate(sheet.facades) if house.spans[k] == [roof.Span(
        0.0, f.side.length_m, 0)] and math.dist(f.side.orientation, (0.0, 1.0)) < EPS)
    shown = roof.house_view(house, north, 0.1)
    assert all(y > house.parts[1].eaves for poly in shown for _, y in poly)


# ——— прямоугольный дом — прежний ———


def test_rectangular_house_sheet_is_byte_for_byte_as_golden(cfg, tmp_path):
    """Прямоугольный дом — одна часть, лист байт в байт с эталоном (gf#518: стандарт чертежа)."""
    req = pipeline.PlanRun(plan=str(SIMPLE), text="A simple one-storey house")
    out = pipeline.generate(req, SIMPLE.read_text(), tmp_path / "run", cfg)
    assert (out / pipeline.SHEET).read_text() == GOLDEN.read_text()


# Контуры реальных домов с узкими уступами (сантиметры разметки): ffh-caroline (2 этажа, пристройки
# в один) и ffh-western. Разметка — копия markup/freefarmhouse/ (gf#322, регрессия после #376).
CONTOURS = SIMPLE.parent / "contours"
REAL = ["ffh-caroline", "ffh-western"]


def real_house(name: str):
    return manual.house(manual.read(CONTOURS / f"{name}.toml"), CFG.data.manual)[0]


@pytest.mark.slow
@pytest.mark.parametrize("name", REAL)
def test_real_house_with_narrow_steps_assembles_and_draws(name):
    """Выбор разреза не ломает сборку: крылья, на которых отметки карниза ложатся, находятся
    перебором разбиений контура; лист и 3D строятся, номера частей хранит сам лист."""
    sample = real_house(name)
    sheet = sample.sheet
    assert sheet.wings and len(sheet.wings) == len(sample.plan.wings)
    assert max(r.part for f in sheet.facades for r in f.runs) < len(sheet.wings)
    assert "<svg" in sheet_svg(sheet, CFG)
    assert house_3d(sheet, CFG)["walls"]


@pytest.mark.slow
def test_sheet_keeps_its_own_part_numbers():
    """Крыша берёт крылья из листа, а не пересчитывает разбиение контура: лист с другим порядком
    крыльев (и номерами в участках) строится так же, как исходный."""
    sheet = real_house("ffh-caroline").sheet
    order = list(reversed(range(len(sheet.wings))))  # новый номер = len - 1 - старый
    renumbered = sheet.model_copy(update={
        "wings": [sheet.wings[k] for k in order],
        "facades": [f.model_copy(update={"runs": [
            r.model_copy(update={"part": len(order) - 1 - r.part}) for r in f.runs]})
            for f in sheet.facades]})
    assert sheet_svg(renumbered, CFG) == sheet_svg(sheet, CFG)


@pytest.mark.slow
def test_sheet_without_wings_and_with_foreign_parts_is_refused_by_code():
    """Лист старой сборки (крыльев нет, участки по другой нарезке) — отказ с кодом
    `sheet_parts_stale`, а не IndexError из крыши."""
    sheet = real_house("ffh-western").sheet
    old = with_foreign_parts(sheet)
    with pytest.raises(parts.StaleParts) as e:
        sheet_svg(old, CFG)
    assert e.value.code == Refusal.SHEET_PARTS_STALE


def test_sheet_without_wings_with_matching_parts_still_draws():
    """Лист без хранимых крыльев, у которого участки ложатся на нынешнее разбиение, рисуется."""
    sheet = annex_sheet()
    assert sheet.wings
    assert sheet_svg(sheet.model_copy(update={"wings": []}), CFG) == sheet_svg(sheet, CFG)


# ——— крыши частей и запретные зоны под кровлей соседа (gf#412) ———

U_TEXT = "A two-storey house with a single-storey wing, gable roof."


def u_sheet(text: str = U_TEXT) -> FacadeSheet:
    """У-образный дом: главный блок 10 × 3 м и два нижних крыла 3,15 × 2 м, двускатная крыша."""
    return bare(text, U_SHAPE)


def _sides(line: roof.Roofline) -> list[float]:
    xs, ys = [c[0] for c in line.corners], [c[1] for c in line.corners]
    return [max(xs) - min(xs), max(ys) - min(ys)]


def test_gable_lower_wing_has_ridge_across_the_wall_not_a_lean_to():
    """Нижнее крыло двускатной крыши опирается на стену главного блока коньком наружу: два ската
    навстречу друг другу, а не один скат в 2–3 м, что поднимается к стене («палатка»). Верх
    кровли — ниже карниза главного блока, конёк — на половине стороны вдоль стены."""
    house = roof.roofs(u_sheet())
    main = max(house.parts, key=lambda p: p.eaves)
    lows = [p for p in house.parts if p is not main]
    assert len(lows) == 2
    for low in lows:
        assert len(low.slopes) == 2
        a, b = low.slopes
        assert a.inward == (-b.inward[0], -b.inward[1])
        top = max(f[2] for _, face in roof.faces(low) for f in face)
        assert top == pytest.approx(low.eaves + low.rise * max(_sides(low)) / 2)
        assert top < main.eaves


def test_lower_roof_overhang_ends_at_line_of_shared_wall():
    """Свес нижней части не висит перед стеной верхней (gf#431, снимок хозяина 11.11 — полоса
    «сквозь дом»): у Г-дома крыло 2,05 × 3 м вровень с фасадом главного — квадрат свеса крыла за
    линией их общей стены, перед фасадом главного, без кровли; свес вдоль фасада крыла остаётся."""
    house = roof.roofs(bare(GABLE))
    low = min(range(len(house.parts)), key=lambda k: house.parts[k].eaves)
    over = house.parts[low].overhang
    xs = [c[0] for c in house.parts[low].corners]
    shared_x, front = min(xs), min(c[1] for c in house.parts[low].corners)
    found = roof.faces(house.parts[low], roof._area(house, low))
    union = shapely.unary_union([shapely.Polygon([(x, y) for x, y, _ in f]) for _, f in found])
    corner = shapely.box(shared_x - over, front - over, shared_x, front)
    assert union.intersection(corner).area < EPS
    assert union.intersection(shapely.box(shared_x, front - over, max(xs), front)).area == \
        pytest.approx(over * (max(xs) - shared_x))


def roof_zones(sheet: FacadeSheet):
    return [(k, z) for k, f in enumerate(sheet.facades) for z in f.side.forbidden
            if z.y0_m is not None]


def test_wall_strips_under_roof_of_lower_wing_are_forbidden_zones():
    """Кровля нижнего крыла со свесом закрывает полосу стены главного блока у торцов крыла: зона
    шириной в свес, высотой от кромки свеса до карниза крыла. За линией общей стены свеса крыла нет
    (gf#431): на стенах блока по сторонам крыла зон нет. Зон плана у дома нет."""
    sheet = u_sheet()
    zones = roof_zones(sheet)
    assert len(zones) == 2 and {k for k, _ in zones} == {4}
    overhang, pitch = sheet.spec.roof.overhang_m, math.radians(sheet.spec.roof.pitch_deg)
    for _, z in zones:
        assert z.x1_m - z.x0_m == pytest.approx(overhang)
        assert z.y1_m == pytest.approx(3.25)
        assert z.y0_m == pytest.approx(3.25 - overhang * math.tan(pitch))
    assert all(z.y0_m is not None for f in sheet.facades for z in f.side.forbidden)


def test_flat_roof_and_rectangle_have_no_roof_zones():
    assert roof_zones(u_sheet("A two-storey house with a single-storey wing, flat roof.")) == []
    rect = pipeline.walls(stub.spec_model("A house", CFG.models.spec),
                          preprocess(SIMPLE.read_text(), Mode.WITH_OPENINGS, CFG.plan),
                          CFG.plan.parts)
    assert roof_zones(rect) == []


def forbidden_windows(sheet: FacadeSheet, k: int, box: tuple[float, float, float, float],
                      floor: int = 1) -> list:
    x, y, w, h = box
    window = Element(id="z1", cls=ElementClass.WINDOW, x_m=x, y_m=y, w_m=w, h_m=h, floor=floor)
    walls = [f.model_copy(update={"elements": [window]}) if n == k else f
             for n, f in enumerate(sheet.facades)]
    out = validate(sheet.model_copy(update={"facades": walls}), CFG.checks)
    return [v for v in out if v.rule is Rule.FORBIDDEN]


def test_validator_rejects_window_under_neighbour_roof():
    """Окно в зоне под кровлей нижнего крыла — ошибка `forbidden` на любом этаже; окно, что кровля
    закрывает меньше чем наполовину, и окно выше зоны — нет."""
    sheet = u_sheet()
    k, z = roof_zones(sheet)[0]
    w, h = z.x1_m - z.x0_m, z.y1_m - z.y0_m
    assert forbidden_windows(sheet, k, (z.x0_m, z.y0_m, w, h))
    assert forbidden_windows(sheet, k, (z.x0_m, z.y0_m, w, h), floor=2)
    assert not forbidden_windows(sheet, k, (z.x0_m, z.y0_m, 1.2, 1.2))  # закрыто 0,11 из 1,44 м²
    assert not forbidden_windows(sheet, k, (z.x0_m, z.y1_m + 0.1, w, h))


def test_model_gets_roof_zones_in_its_wall():
    """Модель видит стену участком, `forbidden` участка несёт зоны под кровлей (x — от края
    участка): страж и токены условия берут их оттуда, как зоны плана."""
    sheet = u_sheet()
    k, z = roof_zones(sheet)[0]
    mid = (z.x0_m + z.x1_m) / 2
    run = next(r for r in sheet.facades[k].runs if r.x0_m <= mid <= r.x1_m)
    wall, items = parts.sub_sheets(sheet)[run.floors]
    n = next(i for i, p in enumerate(items) if p.k == k and p.run == run)
    got = [(g.x0_m, g.x1_m) for g in wall.facades[n].side.forbidden if g.y0_m is not None]
    want = [(a.x0_m - run.x0_m, a.x1_m - run.x0_m) for kk, a in roof_zones(sheet)
            if kk == k and run.x0_m <= (a.x0_m + a.x1_m) / 2 <= run.x1_m]
    assert got == [pytest.approx(w) for w in want] and got


@pytest.mark.slow
@pytest.mark.parametrize("name", REAL)
def test_real_houses_are_not_rejected_by_roof_zones(name):
    """Реальные дома разметки: зоны есть, но рамки окон на них закрыты меньше чем наполовину —
    валидатор их кровлей не бракует."""
    sheet = real_house(name).sheet
    assert roof_zones(sheet)
    assert not [v for v in validate(sheet, CFG.checks) if "кровлей" in v.message]


@pytest.mark.parametrize(("text", "faces", "area", "heights"), [
    (GABLE, 4, 53.8, 90.3029), (TWO_PARTS + " Hip roof.", 7, 67.86, 149.9856),
    (TWO_PARTS + " Shed roof.", 2, 55.1225, 47.2197)])
def test_roof_of_parts_of_different_height_is_as_before_ranking(text, faces, area, heights):
    """Старшинство частей по карнизу, площади и номеру (gf#431, этап В) не меняет дом из частей
    разной высоты: грани, их площадь на плане, высоты вершин и примыкание — как до правки (числа
    сняты с кода до неё; после — без квадрата свеса нижней перед стеной верхней, 0,4 × 0,4 м:
    `facade: Крыша над частями дома`, свес обрывается на линии общей стены, gf#431; площадь и
    высоты — при свесах шага 1 по виду крыши, медианы разметки gf#451: двускатная 0,25 / 0,2,
    вальмовая 0,6, односкатная 0,3 / 0,25)."""
    house = roof.roofs(bare(text))
    found = roof.house_faces(house)
    assert len(found) == faces and len(roof.joints(house)) == 1
    assert sum(shapely.Polygon([(x, y) for x, y, _ in f]).area for f in found) == pytest.approx(
        area, abs=1e-3)
    assert sum(z for f in found for _, _, z in f) == pytest.approx(heights, abs=1e-3)


def test_parts_merge_harmonizes_accent_zones_across_wings_and_main():
    """На ступенчатом доме `parts.merge` согласует акцентную отделку крыльев с главным корпусом:
    если главный корпус без акцентов — акценты на одних крыльях убираются; если у главного есть
    нижний пояс `wainscot` — он протягивается и на крылья на ту же высоту."""
    sheet = bare(TWO_PARTS)
    subs = parts.sub_sheets(sheet)
    items = {floors: pcs for floors, (_, pcs) in subs.items()}
    low = sheet.spec.plinth_m

    # Случай 1: 2-этажный главный корпус без акцентов, 1-этажное крыло с акцентом снизу.
    wing_only = {}
    for floors, (sub, _) in subs.items():
        walls = []
        for w in sub.facades:
            zs = [MaterialZone.rect(ZoneRole.MAIN, PaletteRole.MAIN,
                                    (0.0, low, w.side.length_m, sub.spec.eaves_m))]
            if floors == 1:
                zs.append(MaterialZone.rect(ZoneRole.ACCENT, PaletteRole.ACCENT,
                                            (0.0, low, w.side.length_m, low + 0.9)))
            walls.append(w.model_copy(update={"zones": zs}))
        wing_only[floors] = sub.model_copy(update={"facades": walls})
    merged_plain = parts.merge(sheet, wing_only, items)
    assert not [z for f in merged_plain.facades for z in f.zones if z.role is ZoneRole.ACCENT]

    # Случай 2: 2-этажный главный корпус с поясом `wainscot` (low..low+0.9), крыло без него.
    main_band = {}
    for floors, (sub, _) in subs.items():
        walls = []
        for w in sub.facades:
            zs = [MaterialZone.rect(ZoneRole.MAIN, PaletteRole.MAIN,
                                    (0.0, low, w.side.length_m, sub.spec.eaves_m))]
            if floors == 2:
                zs.append(MaterialZone.rect(ZoneRole.ACCENT, PaletteRole.ACCENT,
                                            (0.0, low, w.side.length_m, low + 0.9)))
            walls.append(w.model_copy(update={"zones": zs}))
        main_band[floors] = sub.model_copy(update={"facades": walls})
    merged_band = parts.merge(sheet, main_band, items)
    wing_runs = [(k, r) for k, f in enumerate(merged_band.facades)
                 for r in f.runs if r.floors == 1]
    assert wing_runs
    for k, r in wing_runs:
        found = [z for z in merged_band.facades[k].zones
                 if z.role is ZoneRole.ACCENT
                 and min(x for x, _ in z.shape) <= r.x0_m + 1e-4
                 and max(x for x, _ in z.shape) >= r.x1_m - 1e-4]
        assert found, f"нет пояса на крыле стороны {k}"
        assert max(y for _, y in found[0].shape) == pytest.approx(low + 0.9)

"""Дымовая труба и водосток (gf#454, `facade: Дымовая труба`, `facade: Водосток`,
`generation: Труба и водосток по словам текста`): кодом на листе, в 3D и IFC; модель их не видит."""

import math

import pytest
import shapely
import vocab
from simple_house import L_SHAPE
from test_manual import PT, finished, markup, side

from genfacade import config, pipeline, roof, roof_items, unfold
from genfacade.datasets import manual
from genfacade.datasets.manual import BadMarkup, Markup
from genfacade.models import stub
from genfacade.parts import Span
from genfacade.plan.preprocess import preprocess
from genfacade.render.house3d import house_3d
from genfacade.render.ifc import counts, house_ifc
from genfacade.render.svg import sheet_svg
from genfacade.roof_items import ItemKind
from genfacade.schema import ChimneySpot, HouseSpec, Mode, RoofKind
from genfacade.train import tokens

CFG = config.load()
LOOK = CFG.sheet.roof_items
SPEC = CFG.models.spec
PITCH35 = math.tan(math.radians(35))
CORNERS = [(0.0, 6.0), (10.0, 6.0), (10.0, 0.0), (0.0, 0.0)]  # по часовой, как контур дома


def _house(slopes: list[roof.Slope], eave: float, gable: float,
           corners: list[tuple[float, float]] = CORNERS) -> roof.HouseRoof:
    """Дом со скатами slopes 35° (10 × 6 м, если corners не заданы), карниз 3,25 м, одна часть."""
    line = roof.Roofline(corners, slopes, 3.25, PITCH35, eave, gable)
    return roof.HouseRoof(corners, [line], [[Span(0.0, 10.0, 0)] for _ in corners])


def gable_house(eave: float = 0.5, gable: float = 0.3) -> roof.HouseRoof:
    """Дом 10 × 6 м, двускатная 35°, карниз 3,25 м, конёк 5,35 м вдоль длинной стороны."""
    return _house([roof.Slope(CORNERS[0], (0.0, -1.0)), roof.Slope(CORNERS[2], (0.0, 1.0))],
                  eave, gable)


def shed_house() -> roof.HouseRoof:
    """Односкатная: низ у стороны y = 0, высокая стена — y = 6."""
    return _house([roof.Slope(CORNERS[2], (0.0, 1.0))], 0.5, 0.3)


def hip_roof(corners: list[tuple[float, float]]) -> roof.HouseRoof:
    """Вальма по четырём сторонам контура corners (как у CORNERS), свесы 0,5 м."""
    c = corners
    slopes = [roof.Slope(c[0], (0.0, -1.0)), roof.Slope(c[1], (-1.0, 0.0)),
              roof.Slope(c[2], (0.0, 1.0)), roof.Slope(c[3], (1.0, 0.0))]
    return _house(slopes, 0.5, 0.5, c)


def hip_house() -> roof.HouseRoof:
    return hip_roof(CORNERS)


def of_gable(spot: ChimneySpot) -> roof_items.Chimney:
    """Единственная труба двускатного дома 10 × 6 м."""
    return roof_items.of_house(gable_house(), [spot], False, LOOK).chimneys[0]


def test_chimney_at_ridge():
    """Сценарий «Труба у конька»: центр в 2,5 м от начала конька, верх 5,85 м, сечение 0,51 м,
    низ — внутри кровли (ниже конька)."""
    found = of_gable(ChimneySpot(along=0.25))
    xs, ys = [p[0] for p in found.footprint], [p[1] for p in found.footprint]
    assert (min(xs) + max(xs)) / 2 == pytest.approx(2.5)  # начало конька — (0, 3)
    assert (min(ys) + max(ys)) / 2 == pytest.approx(3.0)
    assert (max(xs) - min(xs), max(ys) - min(ys)) == pytest.approx((0.51, 0.51))
    assert found.z1 == pytest.approx(5.85, abs=0.01)
    assert 5.35 - PITCH35 * 0.255 - 0.01 <= found.z0 < 5.35


def test_ridge_starts_at_corner_zero():
    """Начало конька — конец, ближний к углу 0 контура части; доля считается от него."""
    line = gable_house().parts[0]
    a, b, top = roof_items.ridge(line)
    assert (a, b) == ((0.0, 3.0), (10.0, 3.0)) and top == pytest.approx(5.35, abs=0.01)
    far = roof.Roofline(line.corners[2:] + line.corners[:2], line.slopes, 3.25, PITCH35, 0.5, 0.3)
    assert roof_items.ridge(far)[0] == (10.0, 3.0)


def test_chimney_on_slope_top_level_with_ridge():
    """Сценарий «Труба на скате»: отступ 2 м от конька — центр в 2 м от него, верх 5,35 м, низ по
    скату ниже."""
    found = of_gable(ChimneySpot(along=0.25, across_m=2.0))
    ys = [p[1] for p in found.footprint]
    assert abs((min(ys) + max(ys)) / 2 - 3.0) == pytest.approx(2.0)  # конёк на y = 3
    assert found.z1 == pytest.approx(3.25 + 3 * PITCH35)
    assert found.z0 < found.z1 - 1.0


def test_chimney_far_from_ridge_under_10_degree_line():
    """Сценарий «Труба далеко от конька»: отступ 3,5 м — верх на 3,5 · tg 10° ниже конька."""
    found = of_gable(ChimneySpot(along=0.25, across_m=-3.5))
    assert found.z1 == pytest.approx(3.25 + 3 * PITCH35 - 3.5 * math.tan(math.radians(10)))
    assert found.z1 > found.z0


def flat_chimney_sheet():
    """Дом разметки с плоской крышей и трубой на виде стороны 1."""
    raw = finished().model_dump(mode="json")
    raw["chimneys"], raw["roof_kind"], raw["pitch_deg"] = [{"side": 1, "x": 150.0}], "flat", 0.0
    return manual.house(Markup.model_validate(raw), CFG.data.manual)[0].sheet


def test_chimney_on_flat_roof_half_metre_above():
    """Сценарий «Труба на плоской крыше»: кровля на 3,0 м — низ 3,0, верх 3,5 м, сечение 0,51 м."""
    sheet = flat_chimney_sheet()
    spec = sheet.spec.model_copy(update={"eaves_m": 3.0})
    found = roof_items.roof_items(sheet.model_copy(update={"spec": spec}), LOOK).chimneys
    assert len(found) == 1 and (found[0].z0, found[0].z1) == pytest.approx((3.0, 3.5))
    xs = [p[0] for p in found[0].footprint]
    assert max(xs) - min(xs) == pytest.approx(0.51)
    aside = spec.model_copy(update={"chimneys": [ChimneySpot(along=0.5, across_m=2.0)]})
    found = roof_items.roof_items(sheet.model_copy(update={"spec": aside}), LOOK).chimneys
    assert found[0].z1 == pytest.approx(3.5)  # на плоской крыше — над кровлей при любом отступе


def hip_10_by_8(spot: ChimneySpot) -> roof_items.Chimney:
    """Единственная труба вальмового дома 10 × 8 м: конёк 2 м от x = 4 до x = 6."""
    house = hip_roof([(0.0, 8.0), (10.0, 8.0), (10.0, 0.0), (0.0, 0.0)])
    return roof_items.of_house(house, [spot], False, LOOK).chimneys[0]


def test_chimney_on_hip_beyond_ridge_end():
    """Сценарий «Труба на вальме»: дом 10 × 8 м, конёк 2 м, труба в 1 м от торцевой стены по оси —
    доля −1,5 (за началом конька), центр в x = 1, y = 4; от конца конька 3 м — верх вровень с
    коньком 6,05 м (3,25 + 4 · tg 35°), низ по вальме ниже."""
    found = hip_10_by_8(ChimneySpot(along=-1.5))
    xs = [p[0] for p in found.footprint]
    ys = [p[1] for p in found.footprint]
    assert ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2) == pytest.approx((1.0, 4.0))
    assert found.z1 == pytest.approx(3.25 + 4 * PITCH35)
    assert found.z0 < found.z1 - 1.0


def test_chimney_on_pyramid_hip_counts_metres_from_peak():
    """Шатёр 8 × 8 м (конька нет): доля — метры вдоль оси от вершины, расстояние до конька — до
    вершины-точки: в 2 м от неё верх вровень с вершиной, в 3,5 м — на линии 10° вниз от неё."""
    house = hip_roof([(0.0, 8.0), (8.0, 8.0), (8.0, 0.0), (0.0, 0.0)])
    top = 3.25 + 4 * PITCH35

    def z1(along: float, across: float) -> float:
        spot = ChimneySpot(along=along, across_m=across)
        return roof_items.of_house(house, [spot], False, LOOK).chimneys[0].z1

    assert z1(2.0, 0.0) == pytest.approx(top)
    assert z1(0.0, -3.5) == pytest.approx(top - 3.5 * math.tan(math.radians(10)))


def test_chimney_on_shed_at_high_side():
    """Односкатная: труба у высокой стороны, внутри контура, верх — высота высокой кромки + 0,5."""
    found = roof_items.of_house(shed_house(), [ChimneySpot(along=0.5)], False, LOOK).chimneys[0]
    high = 3.25 + 6 * PITCH35
    assert found.z1 == pytest.approx(high + 0.5)
    assert all(0 <= x <= 10 and 5.49 - 1e-9 <= y <= 6.0 + 1e-9 for x, y in found.footprint)


def test_flat_roof_has_no_gutters(house):
    flat = house.model_copy(update={"spec": house.spec.model_copy(update={
        "roof": SPEC.roof_shape.roof(RoofKind.FLAT, "roof"), "gutters": True})})
    assert roof_items.roof_items(flat, LOOK) == roof_items.Items([], [], [])


def test_gutters_along_eaves_and_pipe_at_each_end():
    """Сценарий «Водосток двускатного дома»: два желоба по 10 м + свесы фронтонов вдоль длинных
    сторон по краю свеса, по одной трубе у угла на стене (карниз ≤ 12 м), до земли."""
    found = roof_items.of_house(gable_house(), [], True, LOOK)
    assert len(found.gutters) == 2 and len(found.pipes) == 2
    for g in found.gutters:
        assert math.dist(g.a, g.b) == pytest.approx(10.6)
        assert g.z == pytest.approx(3.25 - PITCH35 * 0.5)  # низ кровли у края свеса
    assert sorted(round(g.a[1] + g.b[1], 3) for g in found.gutters) == pytest.approx(
        [-1.125, 13.125])  # край свеса 0,5 м + полжелоба от стены
    for p in found.pipes:
        assert min(abs(p.center[1] + 0.045), abs(p.center[1] - 6.045)) == pytest.approx(0)
        assert min(p.center[0], 10 - p.center[0]) == pytest.approx(LOOK.pipe_inset_m)
        assert p.diameter == 0.09 and p.z_top < found.gutters[0].z


def test_hip_roof_gutters_on_all_sides():
    found = roof_items.of_house(hip_house(), [], True, LOOK)
    assert (len(found.gutters), len(found.pipes)) == (4, 4)


def test_house_without_gutters_flag_has_none():
    found = roof_items.of_house(gable_house(), [], False, LOOK)
    assert (found.chimneys, found.gutters, found.pipes) == ([], [], [])


def test_parted_house_gutters_stay_off_neighbours(cfg, simple_svg):
    """Г-дом: желоба не заходят в стены и под кровлю другой части и не ложатся друг на друга."""
    plan = preprocess(simple_svg(*L_SHAPE), Mode.WITH_OPENINGS, cfg.plan)
    spec = stub.spec_model("", cfg.models.spec)
    spec = spec.model_copy(update={"roof": cfg.models.spec.roof_shape.roof(RoofKind.GABLE, "roof"),
                                   "gutters": True})
    sheet = pipeline.walls(spec, plan)
    house = roof.roofs(sheet)
    assert len(house.parts) > 1
    found = roof_items.roof_items(sheet, LOOK)
    assert found.gutters and found.pipes
    walls = shapely.union_all([shapely.Polygon(p.corners).buffer(-0.01) for p in house.parts])
    lines = [shapely.LineString([g.a, g.b]) for g in found.gutters]
    assert not any(line.intersects(walls) for line in lines)
    for i, one in enumerate(lines):
        for other in lines[i + 1:]:
            assert one.intersection(other).length < 0.01


# ——— лист, 3D, IFC ———

def test_sheet_draws_chimney_gutters_pipes(house):
    """На виде карнизной стены — труба над кровлей, желоб полосой и две трубы у краёв."""
    spec = house.spec.model_copy(update={"chimneys": [ChimneySpot(along=0.25)], "gutters": True})
    sheet = house.model_copy(update={"spec": spec.model_copy(update={
        "roof": SPEC.roof_shape.roof(RoofKind.GABLE, "roof")})})
    svg = sheet_svg(sheet, CFG)
    assert svg.count("roof-item chimney") == 4 and "roof-item gutter" in svg
    assert svg.count("roof-item pipe") >= 2
    assert LOOK.chimney_fill in svg
    plain = sheet.model_copy(update={"spec": sheet.spec.model_copy(
        update={"chimneys": [], "gutters": False})})
    assert "roof-item" not in sheet_svg(plain, CFG)


def test_view_shows_chimney_above_roof_only_on_wall_gutters():
    """Желоб на виде — только у стены, к которой он идёт вдоль; с торца — квадратом."""
    found = roof_items.of_house(gable_house(), [ChimneySpot(along=0.25)], True, LOOK)
    corners = gable_house().corners
    kinds = [[k for k, _ in roof_items.view(found, corners, i)] for i in range(4)]
    assert all(ItemKind.CHIMNEY in row for row in kinds)
    assert kinds[0].count(ItemKind.GUTTER) == 1 and kinds[2].count(ItemKind.GUTTER) == 1
    assert kinds[1].count(ItemKind.GUTTER) == 2  # торцом: оба желоба, передние концы


def test_3d_data_and_ifc_have_objects(house):
    spec = house.spec.model_copy(update={
        "chimneys": [ChimneySpot(along=0.25)], "gutters": True,
        "roof": SPEC.roof_shape.roof(RoofKind.GABLE, "roof")})
    sheet = house.model_copy(update={"spec": spec})
    items = house_3d(sheet, CFG)["items"]
    assert len(items["chimneys"]) == 1
    assert items["chimneys"][0]["z1"] > items["chimneys"][0]["z0"]
    assert len(items["gutters"]) == 2 and len(items["pipes"]) == 2
    text = house_ifc(sheet, CFG)
    got = counts(text)
    assert got["IFCCHIMNEY"] == 1
    assert text.count(",.GUTTER.)") == 2
    assert got["IFCPIPESEGMENT"] >= 2 + 2  # желоба и трубы, плюс отводы
    bare = house_ifc(house.model_copy(update={"spec": spec.model_copy(update={
        "chimneys": [], "gutters": False})}), CFG)
    assert "IFCCHIMNEY" not in counts(bare) and "IFCPIPESEGMENT" not in counts(bare)


# ——— шаг 1 на стабе ———

def spec_of(text: str):
    return stub.spec_model(text, SPEC)


def test_stub_fireplace_gives_chimney_and_gutters():
    spec = spec_of("деревянный дом с камином и двускатной крышей")
    assert spec.chimneys == [ChimneySpot(along=SPEC.chimney_at)] and spec.gutters is True


def test_stub_no_gutters_no_chimney():
    spec = spec_of("кирпичный дом без водостока")
    assert spec.gutters is False and spec.chimneys == []
    assert spec_of("A brick house, no gutters").gutters is False


def test_stub_chimney_words_and_downpipe_is_not_chimney():
    assert spec_of("A house with a chimney").chimneys
    assert spec_of("дом с печью").chimneys
    assert spec_of("дом с водосточной трубой").chimneys == []
    assert spec_of("дом без камина").chimneys == []
    assert spec_of("кирпичный дом").chimneys == []  # слов нет — трубы нет, водосток по умолчанию
    assert spec_of("кирпичный дом").gutters is SPEC.gutters_default


def test_stub_flat_roof_has_neither():
    spec = spec_of("дом с камином и плоской крышей")
    assert spec.roof.kind is RoofKind.FLAT and spec.chimneys == [] and spec.gutters is False


def test_old_json_without_fields_is_valid(raw_house):
    raw_house["spec"].pop("chimneys", None)
    raw_house["spec"].pop("gutters", None)
    from genfacade.schema import FacadeSheet
    sheet = FacadeSheet.model_validate(raw_house)
    assert sheet.spec.chimneys == [] and sheet.spec.gutters is False


# ——— словарь модели ———

def test_model_vocabulary_unchanged_and_condition_ignores_items(house):
    """Модель шага 4 трубу и водосток не видит: словарь тот же, условие не зависит от полей."""
    assert vocab.fingerprint(CFG) == vocab.FROZEN
    with_items = house.model_copy(update={"spec": house.spec.model_copy(
        update={"chimneys": [ChimneySpot(along=0.25)], "gutters": True})})
    assert tokens.condition(with_items, Mode.WITH_OPENINGS, CFG) == tokens.condition(
        house, Mode.WITH_OPENINGS, CFG)


# ——— разметка ———

def chimney_house(x_ft: float, side: int = 1):
    """Дом разметки с одной трубой в x_ft от левого края стены стороны `side`."""
    return chimneys_house([x_ft], side)


def chimneys_house(xs_ft: list[float], side: int = 1):
    raw = finished().model_dump(mode="json")
    raw["chimneys"] = [{"side": side, "x": 100.0 + x * PT} for x in xs_ft]
    raw["gutters"] = True
    return manual.house(Markup.model_validate(raw), CFG.data.manual)[0].sheet.spec


def test_markup_chimney_becomes_ridge_fraction():
    """Труба в 5' и в 15' на виде стены 20' — доли 0,25 и 0,75 (в каком порядке — от начала
    конька); водосток из разметки."""
    near, far = (chimney_house(x).chimneys[0].along for x in (5, 15))
    assert sorted([near, far]) == pytest.approx([0.25, 0.75])
    assert chimney_house(5).gutters is True and near != far


def test_markup_chimney_beyond_wall_clamps_and_far_is_error():
    """Центр за краем стены — труба у торца конька; дальше края кровли на chimney_beyond_m —
    ошибка; неверная сторона — ошибка; плоская крыша трубу принимает."""
    assert chimney_house(-0.5).chimneys[0].along in (0.0, 1.0)
    assert chimney_house(20.5).chimneys[0].along in (0.0, 1.0)
    with pytest.raises(BadMarkup):
        chimney_house(-5)
    with pytest.raises(BadMarkup):
        chimney_house(5, side=9)
    assert len(flat_chimney_sheet().spec.chimneys) == 1  # плоская крыша трубу принимает (gf#471)


def test_eave_view_draws_pipes_and_gutter_over_wall_and_roof(house):
    """На виде карнизной стены труба — 6 деталей (ствол ~0,065 м в 0,15 м от угла, воронка, колено,
    2 хомута, носик), желоб — полоса 0,125 м; в документе они идут после стены и кровли."""
    import re
    spec = house.spec.model_copy(update={
        "gutters": True, "roof": SPEC.roof_shape.roof(RoofKind.GABLE, "roof")})
    svg = sheet_svg(house.model_copy(update={"spec": spec}), CFG)
    group = svg.split('class="facade"')[1].split("</g>")[0]  # первый вид — карнизная стена
    assert group.index('class="roof"') < group.index("roof-item pipe")
    assert group.index('class="roof"') < group.index("roof-item gutter")
    boxes = []
    for m in re.finditer(r'class="roof-item pipe" points="([^"]+)"', group):
        pts = [tuple(map(float, p.split(","))) for p in m[1].split()]
        xs, ys = [x for x, _ in pts], [y for _, y in pts]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    assert len(boxes) == 6
    stem = max(boxes, key=lambda b: b[3] - b[1])
    assert stem[2] - stem[0] == pytest.approx(0.09 * 0.72)
    length = house.facades[0].side.length_m
    center = round((stem[0] + stem[2]) / 2, 3)
    assert min(center, length - center) == pytest.approx(0.15)
    gutter = re.search(r'class="roof-item gutter" points="([^"]+)"', group)[1]
    pts = [tuple(map(float, p.split(","))) for p in gutter.split()]
    assert abs(pts[3][1] - pts[0][1]) == pytest.approx(0.125)
    assert abs(pts[2][1] - pts[1][1]) == pytest.approx(0.125)


def test_markup_two_chimneys_give_two_ridge_fractions():
    """Сценарий «Две трубы»: дом 10 × 6 м, трубы в 2,5 и 7,5 м от края стены вдоль конька — доли
    0,25 и 0,75, на листе и в 3D по две."""
    metres = [side("F", 6), side("L", 10), side("B", 6), side("R", 10)]
    raw = markup(unit="m", plinth=0.3, floor_heights=[3.0], sides=metres, cut=[]).model_dump(
        mode="json") | {"chimneys": [{"side": 1, "x": 100.0 + x * PT} for x in (2.5, 7.5)]}
    sheet = manual.house(Markup.model_validate(raw), CFG.data.manual)[0].sheet
    assert sorted(c.along for c in sheet.spec.chimneys) == pytest.approx([0.25, 0.75])
    assert len(house_3d(sheet, CFG)["items"]["chimneys"]) == 2
    assert counts(house_ifc(sheet, CFG))["IFCCHIMNEY"] == 2
    assert sheet_svg(sheet, CFG).count("roof-item chimney") >= 8


def depth_house(depth_m: float | None):
    """Дом 10 × 6 м (двускатная, конёк вдоль длинной стороны): труба в 5 м от края стороны 1 с
    выносом depth_m."""
    metres = [side("F", 6), side("L", 10), side("B", 6), side("R", 10)]
    mark = {"side": 1, "x": 100.0 + 5 * PT} | ({} if depth_m is None else {"depth_m": depth_m})
    raw = markup(unit="m", plinth=0.3, floor_heights=[3.0], sides=metres, cut=[]).model_dump(
        mode="json") | {"chimneys": [mark]}
    return manual.house(Markup.model_validate(raw), CFG.data.manual)[0].sheet


def test_markup_chimney_depth_gives_offset_from_ridge():
    """Сценарий «Труба на скате»: вынос 1 м от стены длинной стороны у дома шириной 6 м — отступ 2 м
    от конька к этой стене; без выноса — на коньке; труба на листе и в 3D стоит там же."""
    (spot,) = depth_house(1.0).spec.chimneys
    assert abs(spot.across_m) == pytest.approx(2.0) and spot.along == pytest.approx(0.5)
    assert depth_house(None).spec.chimneys[0].across_m == 0.0
    sheet = depth_house(1.0)
    found = roof_items.roof_items(sheet, LOOK).chimneys[0]
    corners = unfold.plan_corners([f.side for f in sheet.facades])
    wall = shapely.LineString([corners[1], corners[2]])  # сторона 1 идёт от угла 1 к углу 2
    centre = shapely.Polygon(found.footprint).centroid
    assert wall.distance(centre) == pytest.approx(1.0)  # центр в 1 м от стены вида
    assert len(house_3d(sheet, CFG)["items"]["chimneys"]) == 1


def test_markup_chimney_depth_beyond_roof_is_error():
    """Вынос, что уводит центр дальше края кровли на chimney_beyond_m, — ошибка разметки."""
    with pytest.raises(BadMarkup):
        depth_house(-5.0)


def test_old_chimney_fractions_read_as_ridge_spots(house):
    """Доли конька прежних файлов — трубы на коньке."""
    old = house.spec.model_dump(mode="json") | {"chimneys": [0.25, 0.75]}
    assert HouseSpec.model_validate(old).chimneys == [
        ChimneySpot(along=0.25), ChimneySpot(along=0.75)]


def test_markup_chimney_depth_past_ridge_end_is_not_clamped():
    """Труба с выносом за торцом конька (на вальме) — доля вне 0–1; без выноса — у торца конька."""
    metres = [side("F", 8), side("L", 10), side("B", 8), side("R", 10)]
    base = markup(unit="m", plinth=0.3, floor_heights=[3.0], sides=metres, cut=[]).model_dump(
        mode="json") | {"roof_kind": "hip", "pitch_deg": 35.0}

    def built(**mark):
        raw = base | {"chimneys": [{"side": 1, "x": 100.0 + 1 * PT} | mark]}
        return manual.house(Markup.model_validate(raw), CFG.data.manual)[0].sheet.spec.chimneys[0]

    assert not 0.0 <= built(depth_m=4.0).along <= 1.0  # x = 1 м от торца: за концом конька
    assert 0.0 <= built().along <= 1.0


def _pipe_overlaps_facade(sheet) -> list[tuple[int, float, str]]:
    """Вернуть список конфликтов (side_k, pipe_x, element_id) между трубами и проёмами/обвязкой."""
    from genfacade.unfold import plan_corners

    items = roof_items.roof_items(sheet, LOOK)
    corners = plan_corners([f.side for f in sheet.facades])
    hits: list[tuple[int, float, str]] = []
    for k, facade in enumerate(sheet.facades):
        at, toward, _ = roof.view_frame(corners, k)
        for p in items.pipes:
            if not roof_items._on_wall(p.wall, p.normal, at, toward):
                continue
            px, _ = at(p.center)
            r = p.diameter / 2
            for e in facade.elements:
                if e.cls not in roof_items._BLOCKING_CLASSES:
                    continue
                if px + r > e.x_m - 1e-4 and px - r < e.x_m + e.w_m + 1e-4:
                    hits.append((k, round(px, 3), e.id))
    return hits


def test_downspouts_never_overlap_openings_and_flip_or_shift():
    """Сточная труба не перекрывает окна, двери и обвязку: перекидка, сдвиг или пропуск."""
    from genfacade.datasets.synthetic import build
    from genfacade.schema import Element, ElementClass

    # 1. На 20 реальных синтетических домах — 0 пересечений труб с проёмами и обвязкой
    for seed in range(20):
        sheet = build.sample(seed, CFG).sheet
        assert _pipe_overlaps_facade(sheet) == [], f"seed={seed}"

    # 2. Конфликт на обоих углах карнизной стены → труба уходит в свободный простенок по центру
    base = next(
        s for seed in range(20)
        if roof.builds(s := build.sample(seed, CFG).sheet)
    )
    spec = base.spec.model_copy(update={"gutters": True})
    base = base.model_copy(update={"spec": spec})
    items0 = roof_items.roof_items(base, LOOK)
    assert items0.pipes
    from genfacade.unfold import plan_corners

    corners = plan_corners([f.side for f in base.facades])
    target_k = next(
        k for k in range(len(base.facades))
        if any(roof_items._on_wall(p.wall, p.normal, *roof.view_frame(corners, k)[:2])
               for p in items0.pipes)
    )
    wall_len = base.facades[target_k].side.length_m
    corner_wins = [
        Element(id="w_left", cls=ElementClass.WINDOW, x_m=0.05, y_m=0.9, w_m=1.4, h_m=1.3, floor=1),
        Element(
            id="w_right", cls=ElementClass.WINDOW,
            x_m=max(1.6, wall_len - 1.45), y_m=0.9, w_m=1.4, h_m=1.3, floor=1,
        ),
    ]
    facades_both = list(base.facades)
    facades_both[target_k] = facades_both[target_k].model_copy(update={"elements": corner_wins})
    sheet_both = base.model_copy(update={"facades": facades_both})
    assert _pipe_overlaps_facade(sheet_both) == []

    # 3. Сплошное остекление по всей стене → конфликтная труба не ставится
    full_glass = [
        Element(
            id="w_full", cls=ElementClass.WINDOW,
            x_m=0.02, y_m=0.4, w_m=wall_len - 0.04, h_m=2.0, floor=1,
        )
    ]
    facades_full = list(base.facades)
    facades_full[target_k] = facades_full[target_k].model_copy(update={"elements": full_glass})
    sheet_full = base.model_copy(update={"facades": facades_full})
    assert _pipe_overlaps_facade(sheet_full) == []

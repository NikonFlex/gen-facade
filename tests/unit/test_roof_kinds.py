"""Мансардная (ломаная) и полувальмовая крыши (gf#543, `facade: Мансардная и полувальмовая крыши`).

Проверяется наблюдаемое: новый вид крыши есть в закрытых наборах (виды, слова текста, подписи,
уклоны), грани и фронтоны 3D покрывают план без дыр на прямоугольном и Г-доме, лист, дом объёмом
и IFC строятся, «Переодеть дом» переключает вид крыши, стаб шага 1 узнаёт её слова. Старые виды
дают прежнюю геометрию.
"""

import math
import re

import pytest
from roof_cover import uncovered
from test_roof import L_HOUSE, bare, wing_house

from genfacade import config, restyle, roof
from genfacade.datasets.synthetic import build
from genfacade.models import stub
from genfacade.render.house3d import house_3d
from genfacade.render.ifc import house_ifc
from genfacade.render.svg import _ridge_top, sheet_svg, tops
from genfacade.schema import EPS, Mode, Roof, RoofKind
from genfacade.train import tokens

CFG = config.load()
NEW = (RoofKind.MANSARD, RoofKind.HALF_HIP)


def ridge_of(line: roof.Roofline) -> float:
    """Верх кровли — самая высокая вершина граней."""
    return max(z for _, face in roof.faces(line) for *_, z in face)


def short_side(sheet) -> int:
    """Номер торцевой (короткой) стены — там фронтон."""
    return min(range(len(sheet.facades)), key=lambda k: sheet.facades[k].side.length_m)


def assert_plan_covered(house) -> None:
    """Над всем планом есть грань кровли — без дыр и разрывов."""
    assert uncovered(house) == pytest.approx(0.0, abs=1e-6)


def gable_top(line: roof.Roofline, sheet, expected: float) -> list[float]:
    """Высоты верха торцевой стены: самая высокая — expected, все — через карниз."""
    above = roof.above_eaves(line, short_side(sheet))
    assert max(y for _, y in above) == pytest.approx(expected)
    return [y for _, y in above]


def mansard_ridge(sheet) -> tuple[float, float]:
    """Конёк и высота перелома мансардной: полпролёта, доля перелома, нижний и верхний уклоны."""
    r = sheet.spec.roof
    half = min(f.side.length_m for f in sheet.facades) / 2
    broken = r.break_frac * half
    low = math.tan(math.radians(r.pitch_deg))
    high = math.tan(math.radians(r.upper_pitch_deg))
    return (sheet.spec.eaves_m + broken * low + (half - broken) * high,
            sheet.spec.eaves_m + broken * low)


def half_hip_levels(sheet) -> tuple[float, float]:
    """Верх усечённого щипца и конёк полувальмовой крыши."""
    r = sheet.spec.roof
    half = min(f.side.length_m for f in sheet.facades) / 2
    rise = math.tan(math.radians(r.pitch_deg))
    ridge = sheet.spec.eaves_m + half * rise
    return ridge - r.hip_frac * half * rise, ridge


# ——— закрытые наборы ———


def test_new_kinds_are_in_every_closed_set():
    """Вид крыши есть в `RoofKind`, в уклонах и свесах настроек, в словах текста и подписях."""
    assert {kind.value for kind in NEW} <= {kind.value for kind in RoofKind}
    shape = CFG.models.spec.roof_shape
    for kind in NEW:
        assert kind in shape.pitch_deg and shape.pitch_deg[kind] > 0
        assert kind in shape.overhang_m
        assert CFG.models.spec.roof_words.get(kind), kind
        assert CFG.viewer.labels.roof.get(kind), kind
    assert shape.upper_pitch_deg[RoofKind.MANSARD] < shape.pitch_deg[RoofKind.MANSARD]


def test_model_sees_new_kinds_as_their_own_tokens():
    """Словарь модели шага 4 знает все 6 видов крыши (gf#559): мансардная и полувальмовая —
    своими токенами, а не образами двускатной и вальмовой."""
    assert tokens.roof_tok(RoofKind.MANSARD) == tokens.tok(RoofKind.MANSARD)
    assert tokens.roof_tok(RoofKind.HALF_HIP) == tokens.tok(RoofKind.HALF_HIP)
    vocab = set(tokens.vocabulary(CFG))
    assert {tokens.tok(kind) for kind in RoofKind} <= vocab


def test_synthetic_builds_new_roofs_and_writes_them_as_tokens():
    """Синтетика на 100 сидах ставит мансардную и полувальмовую крыши по весам стилей, пишет вид
    крыши своим токеном и разбирает ответ назад без ошибок (gf#559)."""
    kinds = set()
    for seed in range(100):
        sheet = build.sample(seed, CFG).sheet
        kind = sheet.spec.roof.kind
        kinds.add(kind)
        answer = tokens.encode(sheet, Mode.WITH_OPENINGS, CFG)
        assert tokens.tok(kind) in answer, (seed, kind)
        back = tokens.decode(tokens.answer(sheet, Mode.WITH_OPENINGS, CFG),
                             tokens.bare(sheet), CFG)
        assert back.spec.roof.kind is kind, seed
        assert len(back.facades) == len(sheet.facades), seed
    assert {RoofKind.MANSARD, RoofKind.HALF_HIP} <= kinds, sorted(kinds)


def test_styles_set_pitch_for_new_kinds():
    """Хотя бы у одного стиля задан уклон для каждого нового вида — styles.toml знает их."""
    for kind in NEW:
        assert any(kind in rule.pitch_deg for rule in CFG.styles.styles.values()), kind


def test_mansard_roof_takes_defaults_when_built_without_upper_pitch():
    """Крыша из разметки без верхнего уклона читается: верхний — от нижнего, не отказ."""
    kind = Roof(kind=RoofKind.MANSARD, pitch_deg=60.0, overhang_m=0.4)
    assert kind.upper_pitch_deg is None or 0 < kind.upper_pitch_deg < 60.0


# ——— геометрия 3D ———


def test_mansard_has_steep_low_slopes_and_shallow_upper_slopes():
    """Мансардная: у каждой длинной стены два ската — крутой вниз и пологий вверх; конёк и
    перелом на своих высотах, на торце — ломаный фронтон."""
    sheet = bare(RoofKind.MANSARD)
    line = roof.roofline(sheet)
    assert line is not None
    assert len(line.slopes) == 4  # два ската от каждой из двух длинных стен
    rises = sorted(round(line.slope_rise(s), 6) for s in line.slopes)
    assert rises[0] == pytest.approx(math.tan(math.radians(sheet.spec.roof.upper_pitch_deg)))
    assert rises[-1] == pytest.approx(math.tan(math.radians(sheet.spec.roof.pitch_deg)))
    ridge, broken = mansard_ridge(sheet)
    assert ridge_of(line) == pytest.approx(ridge)
    top = gable_top(line, sheet, ridge)
    assert any(abs(y - broken) <= EPS for y in top)  # излом фронтона на переломе
    assert_plan_covered(roof.roofs(sheet))


def test_half_hip_truncates_the_gable_and_hips_above_it():
    """Полувальмовая: на торце усечённый щипец с горизонтальным верхом, выше — малый вальмовый
    скат до конька; конёк ниже, чем у двускатной той же высоты не бывает, план покрыт."""
    sheet = bare(RoofKind.HALF_HIP)
    line = roof.roofline(sheet)
    assert line is not None
    assert len(line.slopes) == 4  # два ската от длинных стен и по малой вальме на торцах
    cut, ridge = half_hip_levels(sheet)
    assert ridge_of(line) == pytest.approx(ridge)
    top = gable_top(line, sheet, cut)  # щипец усечён, не до конька
    assert sum(abs(y - cut) <= EPS for y in top) >= 2  # верх усечения — отрезок
    assert_plan_covered(roof.roofs(sheet))


@pytest.mark.parametrize("kind", NEW)
def test_roof_covers_l_house_without_holes(kind):
    """Г-дом: у каждого крыла своя крыша нового вида, план покрыт без дыр и разрывов."""
    sheet, house = wing_house(L_HOUSE, kind)
    assert house is not None and len(house.parts) == 2
    assert all(line.slopes for line in house.parts)
    assert roof.house_faces(house)
    assert_plan_covered(house)


@pytest.mark.parametrize("kind", [RoofKind.GABLE, RoofKind.HIP, RoofKind.SHED])
def test_existing_roofs_keep_their_geometry(kind):
    """Общая модель скатов не сдвинула прежние виды: у них по одному уклону на скат и свой конёк."""
    sheet = bare(kind)
    line = roof.roofline(sheet)
    assert line is not None
    assert {line.slope_rise(s) for s in line.slopes} == {line.rise}
    assert_plan_covered(roof.roofs(sheet))


# ——— лист 2D ———


@pytest.mark.parametrize("kind", NEW)
def test_sheet_draws_the_new_roof_and_the_ridge_mark(kind):
    """Лист строится, кровля и стена над карнизом на месте, отметка конька — на верхе кровли."""
    sheet = bare(kind)
    svg = sheet_svg(sheet, CFG)
    assert svg.count('class="roof"') >= 4
    expected = (mansard_ridge(sheet)[0] if kind is RoofKind.MANSARD
                else half_hip_levels(sheet)[1]) + CFG.sheet.roof.thickness_m
    assert _ridge_top(sheet, tops(sheet, CFG)) == pytest.approx(expected)


# ——— 3D и IFC ———


@pytest.mark.parametrize("kind", NEW)
def test_3d_roof_has_faces_thickness_and_boards(kind):
    """Дом объёмом: грани кровли есть, у кровли толщина и лобовые/коньковые доски."""
    sheet = bare(kind)
    data = house_3d(sheet, CFG)["roof"]
    assert data["faces"] and len(data["faces"]) >= 2
    assert data["thickness_m"] > 0 and data["fascia_m"] > 0 and data["ridge_w_m"] > 0
    # фронтон торца — либо гранью крыши, либо слит с силуэтом стены (одна текстура)
    assert data["above"] or roof.merged_walls(sheet)


@pytest.mark.parametrize("kind", NEW)
def test_ifc_exports_roof_without_errors(kind):
    """IFC: дом выгружается, крыша — один IfcRoof с плитами по граням."""
    sheet = bare(kind)
    text = house_ifc(sheet, CFG)
    assert "IFCROOF(" in text and "IFCSLAB(" in text
    assert text.count(".ROOF.") >= 2
    roof = re.search(r"IFCROOF\([^\n]*?\.([A-Z_]+)\.\);", text)
    assert roof and roof.group(1) == ("MANSARD_ROOF" if kind is RoofKind.MANSARD
                                      else "NOTDEFINED")


# ——— «Переодеть дом» ———


def _openings(sheet):
    return {e.id: (e.x_m, e.y_m, e.w_m, e.h_m) for f in sheet.facades for e in f.elements}


@pytest.mark.parametrize("kind", NEW)
def test_restyle_switches_roof_kind_without_moving_openings(house, kind):
    """Переодевание ставит новый вид крыши и обратно, проёмы не сдвигаются, дом строится."""
    before = _openings(house)
    new, _ = restyle.restyle_sheet(house, CFG, style="classic", palette_seed=1, roof_kind=kind)
    assert new.spec.roof.kind is kind and new.spec.roof.pitch_deg > 0
    assert _openings(new) == before
    assert house_3d(new, CFG)["roof"]["faces"]
    back, _ = restyle.restyle_sheet(new, CFG, style="classic", palette_seed=1,
                                    roof_kind=RoofKind.GABLE)
    assert back.spec.roof.kind is RoofKind.GABLE


# ——— слова текста (стаб шага 1) ———


@pytest.mark.parametrize(("text", "kind"), [
    ("дом с мансардной крышей", RoofKind.MANSARD),
    ("a house with a mansard roof", RoofKind.MANSARD),
    ("дом с ломаной крышей", RoofKind.MANSARD),
    ("дом с полувальмовой крышей", RoofKind.HALF_HIP),
    ("a house with a half-hip roof", RoofKind.HALF_HIP),
])
def test_stub_recognises_new_roof_words(text, kind):
    """Слова «мансардная», «ломаная», «mansard» и «полувальмовая», «half-hip» ставят вид крыши."""
    spec = stub.spec_model(text, CFG.models.spec)
    assert spec.roof.kind is kind
    assert spec.roof.pitch_deg > 0
    assert spec.roof.upper_pitch_deg is None or spec.roof.kind is RoofKind.MANSARD

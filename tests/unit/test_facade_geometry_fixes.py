"""Исправление геометрических дефектов 2D/3D фасадов (gf#562):
стены перепада 3D, обрезка декора по силуэту, козырьки (низкий свес, терраса, форма и материал),
1 труба водостока на карнизе ≤ 12 м, высота одноэтажной террасы по 1-му этажу.
"""

import math

import pytest
import shapely
from simple_house import U_SHAPE

from genfacade import derive, pipeline, porch_roofs, restyle, roof, roof_items
from genfacade.models import stub
from genfacade.parts import Span
from genfacade.plan.preprocess import preprocess
from genfacade.render.decor import wall_decor
from genfacade.render.house3d import house_3d
from genfacade.render.svg import element_fill, element_material, pen_for
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    Mode,
    PaletteRole,
    PorchKind,
    PorchRoof,
    Roof,
    RoofKind,
    Trim,
)

PITCH35 = math.tan(math.radians(35))


def _gable_house_of(length: float, width: float = 6.0) -> roof.HouseRoof:
    corners = [(0.0, width), (length, width), (length, 0.0), (0.0, 0.0)]
    slopes = [roof.Slope(corners[0], (0.0, -1.0)), roof.Slope(corners[2], (0.0, 1.0))]
    line = roof.Roofline(corners, slopes, 3.25, PITCH35, 0.4, 0.3)
    return roof.HouseRoof(corners, [line], [[Span(0.0, length, 0)] for _ in corners])


def _stepped_u_house(cfg, simple_svg):
    plan = preprocess(simple_svg(*U_SHAPE), Mode.WITH_OPENINGS, cfg.plan)
    spec = stub.spec_model("A two-storey modern house with a single-storey wing and flat roof.",
                           cfg.models.spec)
    return pipeline.walls(spec, plan, cfg.plan.parts)


def test_stepped_u_house_3d_has_closing_step_walls(cfg, simple_svg):
    """П-дом (2-этажное ядро 6,0 м + 1-этажные крылья 3,25 м, плоская крыша): в 3D есть две
    вертикальные закрывающие стены перепада от 3,25 до 6,0 м в основном материале стены."""
    sheet = _stepped_u_house(cfg, simple_svg)
    data = house_3d(sheet, cfg)
    above = data["roof"]["above"]
    assert len(above) == 2
    assert data["roof"]["wall_material"] == PaletteRole.MAIN
    for poly in above:
        zs = {round(z, 3) for _, _, z in poly}
        assert sorted(zs) == pytest.approx([3.25, 6.0])
        xs = {round(x, 3) for x, _, _ in poly}
        ys = {round(y, 3) for _, y, _ in poly}
        assert len(xs) == 1 or len(ys) == 1  # вертикальная стена вдоль оси плана


def _corniced_u_house(cfg, simple_svg):
    sheet = _stepped_u_house(cfg, simple_svg)
    corniced = [
        f.model_copy(update={"elements": [
            Element(id=f"c{j}", cls=ElementClass.CORNICE, x_m=r.x0_m,
                    y_m=round(r.eaves_m - 0.18, 3), w_m=r.x1_m - r.x0_m, h_m=0.18,
                    material=PaletteRole.TRIM)
            for j, r in enumerate(f.runs)
        ]})
        for f in sheet.facades
    ]
    return house_3d(sheet.model_copy(update={"facades": corniced}), cfg)


def test_stepped_u_house_3d_has_step_cornices_when_house_has_cornice(cfg, simple_svg):
    """П-дом с плоской крышей и карнизом: карниз стен перепада высот (`step_walls`) повторяет
    ступенчатый профиль `cornice_steps` (а не гладкий брус), а карниз на вогнутом стыке стен
    разной высоты примыкает к углу вплотную (`flush_left=True`)."""
    data = _corniced_u_house(cfg, simple_svg)
    steps = cfg.drawing.house3d.cornice_steps
    step_cornices = data["roof"]["step_cornices"]
    assert len(step_cornices) == 2 * len(steps)
    zs = sorted({(round(c["z0"], 4), round(c["z1"], 4)) for c in step_cornices})
    want_zs = sorted(
        (round(6.0 - 0.18 + f0 * 0.18, 4),
         round(6.0 - 0.18 + (steps[i + 1][1] if i + 1 < len(steps) else 1.0) * 0.18, 4))
        for i, (_, f0) in enumerate(steps)
    )
    assert zs == want_zs
    # Вогнутые стыки стен разной высоты не отступают от угла, иначе возникает разрыв карниза
    concave_cornices = [
        r for w in data["walls"] if not w["convex_left"]
        for r in w["relief"] if r["cls"] == ElementClass.CORNICE and r["x0"] <= 0.01
    ]
    assert concave_cornices and all(r.get("flush_left") is True for r in concave_cornices)


def test_stepped_u_house_3d_lower_wing_slabs_do_not_wrap_onto_higher_walls(cfg, simple_svg):
    """Плита 1-этажного крыла не заезжает «языком» за линию примыкания к 2-этажному ядру
    на боковые стены высокой части."""
    data = _corniced_u_house(cfg, simple_svg)
    slabs = data["roof"]["slabs"]
    high = next(s for s in slabs if s["height_m"] > 5.0)
    lows = [s for s in slabs if s["height_m"] < 5.0]
    assert len(lows) == 2
    out = cfg.drawing.house3d.relief_cls[ElementClass.CORNICE]
    high_y_max = max(y for _, y in high["shape"]) - out
    for low in lows:
        assert len(low["shape"]) == 4
        assert min(y for _, y in low["shape"]) >= high_y_max - EPS


@pytest.mark.parametrize("style", ["chalet", "classic", "english"])
def test_decor_on_gable_wall_stays_inside_silhouette(house, cfg, style):
    """Декор (`half_timber`, `quoins`, `pilasters`) на стене со щипцом обрезается по реальному
    полигону силуэта, а не по прямоугольнику до конька."""
    gable_silhouette = [(0.0, 0.0), (10.0, 0.0), (10.0, 3.25), (5.0, 6.25), (0.0, 3.25)]
    facade = house.facades[0].model_copy(update={"silhouette": gable_silhouette})
    spec = house.spec.model_copy(update={"style": style})
    decor = wall_decor(facade, spec, cfg)
    assert decor.pieces
    bounds = shapely.Polygon(gable_silhouette).buffer(EPS)
    for piece in decor.pieces:
        for x, y in piece.shape:
            assert bounds.contains(shapely.Point(x, y))


def test_no_canopy_under_low_mansard_eave_or_porch_roof(house, cfg):
    """Козырёк двери не строится под низкой кромкой свеса мансардной крыши (60°, свес 0,4 м →
    2,56 м ≤ верх двери + 0,3 м) и под навесом террасы (`PorchRoof`)."""
    mansard = Roof(kind=RoofKind.MANSARD, pitch_deg=60.0, upper_pitch_deg=20.0,
                   overhang_m=0.4, material="roof")
    door = Element(id="d1", cls=ElementClass.DOOR, x_m=3.0, y_m=0.5, w_m=0.9, h_m=2.1, floor=1)
    spec_1f = house.spec.model_copy(update={
        "roof": mansard, "eaves_m": 3.25,
        "trim": house.spec.trim.model_copy(update={"canopy": "flat"}),
    })
    got_low = derive.place([door], {"d1": {Trim.CANOPY}},
                           derive.Wall(spec_1f, 10.0, cfg.derive, side=0))
    assert not [e for e in got_low if e.cls is ElementClass.CANOPY]

    spec_2f = spec_1f.model_copy(update={"floors": 2, "floor_heights_m": [2.75, 2.75],
                                         "eaves_m": 6.0})
    got_high = derive.place([door], {"d1": {Trim.CANOPY}},
                            derive.Wall(spec_2f, 10.0, cfg.derive, side=0))
    assert [e for e in got_high if e.cls is ElementClass.CANOPY]

    terrace = PorchRoof(side=0, x_m=(2.0, 5.0), depth_m=2.5, bottom_m=2.75, top_m=3.1,
                        kind=PorchKind.SHED, posts=3)
    spec_porch = spec_2f.model_copy(update={"porch_roofs": [terrace]})
    got_porch = derive.place([door], {"d1": {Trim.CANOPY}},
                             derive.Wall(spec_porch, 10.0, cfg.derive, side=0))
    assert not [e for e in got_porch if e.cls is ElementClass.CANOPY]

    canopy = Element(id="k_d1", cls=ElementClass.CANOPY, x_m=2.8, y_m=2.65, w_m=1.3, h_m=0.25,
                     floor=1, parent="d1", material="trim")
    facades = [
        f.model_copy(update={"elements": [door, canopy]}) if k == 0 else f
        for k, f in enumerate(house.facades)
    ]
    settled = porch_roofs.settled(house.model_copy(update={"spec": spec_1f, "facades": facades}),
                                  cfg)
    assert not [e for e in settled.facades[0].elements if e.cls is ElementClass.CANOPY]


def test_roof_items_single_pipe_up_to_12m_and_two_above(cfg):
    """Карниз ≤ 12 м получает 1 трубу и уклон желоба 0,008·L; длинный > 12 м — 2 трубы."""
    look = cfg.sheet.roof_items
    for length in (10.0, 12.0):
        found = roof_items.of_house(_gable_house_of(length), [], True, look)
        assert len(found.gutters) == 2 and len(found.pipes) == 2
        for g in found.gutters:
            za, zb = g.z_ends()
            assert abs(za - zb) == pytest.approx(0.008 * math.dist(g.a, g.b))

    long_house = roof_items.of_house(_gable_house_of(14.0), [], True, look)
    assert len(long_house.gutters) == 2 and len(long_house.pipes) == 4


def test_terrace_height_follows_first_floor_and_flat_slab_for_modern(cfg):
    """Одноэтажная терраса стаба на 2-этажном доме опирается на уровень 1-го этажа (не 4,76 м),
    а для `RoofKind.FLAT` (`modern`) строится плоской плитой толщиной ~0,25 м."""
    chalet = stub.spec_model("A two-storey chalet house with a terrace.", cfg.models.spec)
    assert len(chalet.porch_roofs) == 1
    p_chalet = chalet.porch_roofs[0]
    assert 2.65 <= p_chalet.bottom_m <= 2.85
    assert p_chalet.top_m <= chalet.floor_heights_m[0] + 0.35 + EPS
    assert p_chalet.kind is PorchKind.SHED

    modern = stub.spec_model("A two-storey modern house with a flat roof and terrace.",
                             cfg.models.spec)
    assert len(modern.porch_roofs) == 1
    p_modern = modern.porch_roofs[0]
    assert p_modern.kind is PorchKind.FLAT
    assert p_modern.top_m - p_modern.bottom_m == pytest.approx(0.25)
    assert p_modern.top_m <= modern.floor_heights_m[0] + 0.35 + EPS


def test_canopy_form_matches_roof_kind_and_uses_roof_material(house, cfg):
    """Форма козырька согласована с видом крыши (`FLAT`/`SHED` не допускают `gable`/`arched`),
    а заливка козырька в 2D и 3D берёт материал и цвет `roof` дома."""
    for flat_kind in (RoofKind.FLAT, RoofKind.SHED):
        assert derive.canopy_for_roof("gable", flat_kind) == "flat"
        assert derive.canopy_for_roof("arched", flat_kind) == "flat"
        assert derive.canopy_for_roof("bracket", flat_kind) == "bracket"
        assert derive.canopy_for_roof("none", flat_kind) == "none"
    for sloped_kind in (RoofKind.GABLE, RoofKind.HIP, RoofKind.HALF_HIP, RoofKind.MANSARD):
        assert derive.canopy_for_roof("gable", sloped_kind) == "gable"
        assert derive.canopy_for_roof("arched", sloped_kind) == "arched"

    spec_gable_canopy = house.spec.model_copy(update={
        "trim": house.spec.trim.model_copy(update={"canopy": "gable"}),
    })
    sheet_gable = house.model_copy(update={"spec": spec_gable_canopy})
    restyled, _ = restyle.restyle_sheet(sheet_gable, cfg, style="modern", roof_kind=RoofKind.FLAT)
    assert restyled.spec.trim.canopy == "flat"

    canopy = Element(id="k_d1", cls=ElementClass.CANOPY, x_m=6.8, y_m=2.65, w_m=1.3, h_m=0.1,
                     floor=1, parent="d1", material="trim")
    pen = pen_for(house, cfg)
    assert element_material(canopy, pen) == PaletteRole.ROOF
    assert element_fill(canopy, pen) == pen.colors[PaletteRole.ROOF]

    with_canopy = house.model_copy(update={"facades": [
        f.model_copy(update={"elements": [*f.elements, canopy]}) if k == 0 else f
        for k, f in enumerate(house.facades)
    ]})
    relief = next(r for r in house_3d(with_canopy, cfg)["walls"][0]["relief"]
                  if r["cls"] is ElementClass.CANOPY)
    assert relief["material"] == PaletteRole.ROOF
    assert relief["color"] == pen.colors[PaletteRole.ROOF]

"""Геометрия листа после правок и вырожденные входы (gf#611)."""

import pytest
import shapely
from fastapi import FastAPI
from fastapi.testclient import TestClient
from simple_house import L_SHAPE

from genfacade import edit, guidelines, pipeline, restyle, roof_items
from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.plan import mesh3d
from genfacade.render.decor import wall_decor
from genfacade.render.svg import sheet_svg
from genfacade.schema import EPS, ElementClass, RoofKind, Rule, WallDecorKind, WindowGrid, ZoneRole
from genfacade.unfold import plan_corners
from genfacade.validate import validate
from genfacade.viewer import newhouse


def _edit(sheet, cfg, **fields):
    response = Step1Response(patch=Step1Patch(**fields))
    return edit.apply_edit(sheet, response, cfg).sheet


def _check(sheet, cfg):
    assert not [v for v in validate(sheet, cfg.checks) if v.rule in (Rule.OUTSIDE, Rule.FINISH)]
    for wall in sheet.facades:
        polygon = shapely.Polygon(wall.silhouette)
        assert all(polygon.covers(shapely.Polygon(z.shape)) for z in wall.zones)


@pytest.mark.parametrize(("start", "steps"), [("", (2, 3)), ("трёхэтажный дом", (1,))])
def test_floor_change(lay_out, cfg, start, steps):
    sheet = lay_out(text=start)
    assert sheet.spec.floors == (3 if start else 1)
    for floors in steps:
        sheet = _edit(sheet, cfg, floors=floors)
        _check(sheet, cfg)
        for wall in sheet.facades:
            assert max(y for _, y in wall.silhouette) == sheet.spec.eaves_m
            assert {e.floor for e in wall.elements if e.cls is ElementClass.WINDOW} == set(
                range(1, floors + 1))


def test_floor_finish(house, cfg):
    upper = _edit(house, cfg, floors=2)
    accent = next(z for z in upper.facades[0].zones if z.role is ZoneRole.ACCENT)
    assert max(y for _, y in accent.shape) == upper.spec.eaves_m


@pytest.fixture
def wings(house, cfg, preprocess_svg, simple_svg):
    plan = preprocess_svg(simple_svg(*L_SHAPE))
    spec = _edit(house, cfg, floors=2, wing_floors=1, roof_kind=RoofKind.GABLE).spec
    return pipeline.walls(spec, plan, cfg.plan.parts)


def test_wing_levels(wings, cfg):
    assert any(f.runs for f in wings.facades)
    level = _edit(wings, cfg, wing_floors=2)
    assert not any(f.runs for f in level.facades)
    _check(level, cfg)
    stepped = _edit(level, cfg, wing_floors=1)
    for actual, expected in zip(stepped.facades, wings.facades, strict=True):
        for run, before in zip(actual.runs, expected.runs, strict=True):
            assert (run.part, run.floors) == (before.part, before.floors)
            assert (run.x0_m, run.x1_m, run.eaves_m) == pytest.approx(
                (before.x0_m, before.x1_m, before.eaves_m), abs=EPS)
    _check(stepped, cfg)


def test_wing_roofs(wings, cfg):
    assert wings.roofs
    flat, _ = restyle.restyle_sheet(wings, cfg, roof_kind=RoofKind.FLAT)
    assert not flat.roofs


def test_decor(house, cfg):
    decorated = _edit(house, cfg, wall_decor=WallDecorKind.HALF_TIMBER)
    plain = _edit(decorated, cfg, wall_decor=WallDecorKind.NONE)
    assert wall_decor(decorated.facades[0], decorated.spec, cfg).kind is WallDecorKind.HALF_TIMBER
    assert wall_decor(plain.facades[0], plain.spec, cfg).kind is WallDecorKind.NONE
    assert sheet_svg(plain, cfg) != sheet_svg(decorated, cfg)


@pytest.mark.parametrize("style", [None, "classic"])
def test_grid(house, cfg, style):
    window = next(e for e in house.facades[0].elements if e.cls is ElementClass.WINDOW)
    window.variant = None
    changed = _edit(house, cfg, style=style, window_grid=WindowGrid.COLONIAL)
    after = next(e for e in changed.facades[0].elements if e.id == window.id)
    assert after.variant and after.variant.muntin is WindowGrid.COLONIAL


def test_porch(lay_out, cfg):
    sheet = _edit(lay_out(), cfg, canopy="flat")
    assert any(e.cls is ElementClass.CANOPY for e in sheet.facades[0].elements)
    porch = lay_out(text="дом с террасой").spec.porch_roofs[0]
    sheet.spec.porch_roofs.append(porch.model_copy(update={"x_m": (6, 9)}))
    styled, _ = restyle.restyle_sheet(sheet, cfg)
    assert not any(e.cls is ElementClass.CANOPY for e in styled.facades[0].elements)


def test_zero_wall(house):
    house.spec.eaves_m = house.spec.plinth_m
    assert guidelines.opening_share({}, house, None) == []


def test_zero_plan(sample):
    sample.plan.outline = [(0, 0), (1, 0), (2, 0)]
    assert guidelines.light_ratio({}, sample.sheet, sample.plan) == []


def test_missing_seed(cfg, monkeypatch):
    monkeypatch.setattr(newhouse, "MAX_VARIANT", 1)
    app = FastAPI()
    newhouse.api(app, cfg)
    response = TestClient(app).get("/api/plans/random/u/21.svg")
    assert response.status_code == 400


def test_flat_courtyard(house):
    ring = [(0, 0), (0, 8), (2, 8), (2, 1), (10, 1), (10, 8), (12, 8), (12, 0)]
    sheet = pipeline.walls(house.spec, mesh3d._plan(ring))
    poly = shapely.Polygon(plan_corners([f.side for f in sheet.facades]))
    assert not poly.contains(poly.centroid)
    site = roof_items.site(sheet)
    assert site and shapely.LineString([site.a, site.b]).covers(poly.representative_point())


@pytest.mark.parametrize(("text", "decor", "grid"), [
    ("Добавь фахверк и колониальную сетку", WallDecorKind.HALF_TIMBER, WindowGrid.COLONIAL),
    ("Угловой руст и окна крафтсман", WallDecorKind.QUOINS, WindowGrid.CRAFTSMAN),
    ("Пилястры и фрамуга", WallDecorKind.PILASTERS, WindowGrid.TRANSOM),
    ("Без руста и без раскладки", WallDecorKind.NONE, WindowGrid.NONE),
])
def test_stub_details(text, decor, grid, cfg):
    patch = edit.stub_edit(text, {}, cfg).patch
    assert patch.wall_decor is decor and patch.window_grid is grid
    assert patch.style is None


def test_rebuild_gable_window(house, cfg, monkeypatch):
    calls = []
    for module, name in [(pipeline.entrance_gable, "chosen"), (pipeline.roof, "with_covered")]:
        original = getattr(module, name)

        def record(*args, original=original, name=name):
            calls.append(name)
            return original(*args)

        monkeypatch.setattr(module, name, record)
    wall = house.facades[0]
    window = next(e for e in wall.elements if e.cls is ElementClass.WINDOW)
    wall.elements.append(window.model_copy(update={
        "id": "attic", "fixed": [], "floor": None, "y_m": house.spec.eaves_m + 0.5}))
    upper = _edit(house, cfg, floors=2)
    assert not any(e.id == "attic" for e in upper.facades[0].elements)
    assert calls == ["chosen", "with_covered"]


def test_stepped_response_skips_global_levels(wings, cfg, monkeypatch):
    checked = pipeline.Checked(wings, wings, [], {})
    monkeypatch.setattr(pipeline, "snap", lambda *_: pytest.fail("глобальная привязка"))
    monkeypatch.setattr(pipeline, "validate", lambda *_: [])
    response = Step1Response(patch=Step1Patch(window_grid=WindowGrid.COLONIAL))
    pipeline._layout_response(checked, response, cfg)


def test_invalid_wall_op_refused(house, cfg, monkeypatch):
    response = edit.stub_edit("без окон", {}, cfg)
    assert response.wall_ops
    checked = pipeline.Checked(house, house, [], {})
    invalid = house.model_copy(deep=True)
    invalid.facades[0].elements.clear()
    monkeypatch.setattr(pipeline, "validate", lambda *_: validate(invalid, cfg.checks))
    with pytest.raises(pipeline.ModelError):
        pipeline._layout_response(checked, response, cfg)

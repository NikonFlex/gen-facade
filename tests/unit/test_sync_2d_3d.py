"""Синхронизация 2D-фасадов с 3D-моделью (gf#567): детализированный 2D-водосток,
тоновая вариация паттернов отделки и градиентное остекление, закрывающие стены перепада
на сводном 2D-виде ступенчатого дома с плоской крышей."""

from xml.etree import ElementTree

import pytest
from sheets import with_kind
from simple_house import U_SHAPE

from genfacade import parts, pipeline, roof_items, unfold
from genfacade.models import stub
from genfacade.plan.preprocess import preprocess
from genfacade.render import hatch
from genfacade.render.parse import parse_sheet_svg
from genfacade.render.svg import GLASS_GRAD_ID, sheet_svg
from genfacade.roof_items import ItemKind
from genfacade.schema import Mode, RoofKind


def _bbox(poly: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [x for x, _ in poly]
    ys = [y for _, y in poly]
    return min(xs), min(ys), max(xs), max(ys)


def test_2d_downspout_has_funnel_knee_clamps_and_spout(house, cfg):
    """2D-водосток повторяет геометрию 3D: тонкий ствол (~0,065 м) до 0,18 м, воронка под желобом,
    наклонное колено, 2 хомута и сливной носик внизу."""
    spec = house.spec.model_copy(update={
        "gutters": True,
        "roof": cfg.models.spec.roof_shape.roof(RoofKind.GABLE, "roof"),
    })
    sheet = house.model_copy(update={"spec": spec})
    look = cfg.sheet.roof_items
    found = roof_items.roof_items(sheet, look)
    corners = unfold.plan_corners([f.side for f in sheet.facades])

    eave_pipes = [poly for kind, poly in roof_items.view(found, corners, 0)
                  if kind is ItemKind.PIPE]
    # На карнизной стене 1 труба из 6 деталей: ствол, воронка, колено, 2 хомута, сливной носик
    assert len(eave_pipes) == 6
    thin_d = look.pipe_m * 0.72
    boxes = [_bbox(p) for p in eave_pipes]

    # Ствол: самый высокий вертикальный элемент шириной ~0,065 м (не 0,09), низ на 0,18 м
    stem = max(boxes, key=lambda b: b[3] - b[1])
    assert stem[2] - stem[0] == pytest.approx(thin_d, abs=1e-4)
    assert stem[1] == pytest.approx(0.18, abs=1e-4)

    # Сливной носик внизу: от 0,08 до 0,18 м (труба не упирается прямоугольником в y = 0)
    assert min(b[1] for b in boxes) == pytest.approx(0.08, abs=1e-4)

    # Воронка под желобом: шире ствола (~1,55 * d), высота 0,08 м
    funnel = max(boxes, key=lambda b: b[3])
    assert funnel[2] - funnel[0] == pytest.approx(thin_d * 1.55, abs=1e-3)
    assert funnel[3] - funnel[1] == pytest.approx(0.08, abs=1e-4)

    # Два хомута: тонкие (0,03 м), шире ствола (~1,35 * d)
    clamps = [b for b in boxes
              if abs((b[3] - b[1]) - 0.03) < 1e-3 and abs((b[2] - b[0]) - thin_d * 1.35) < 1e-3]
    assert len(clamps) == 2

    # Наклонное колено на торцевом виде (стена 1): соединяет ствол с воронкой под свесом
    gable_pipes = [poly for kind, poly in roof_items.view(found, corners, 1)
                   if kind is ItemKind.PIPE]
    assert len(gable_pipes) >= 6

    svg = sheet_svg(sheet, cfg)
    assert svg.count('class="roof-item pipe"') >= 12


def test_2d_hatch_has_tone_variation_and_gradient_glass(house, cfg):
    """2D-стекло рисуется градиентом `window-glass-grad`, паттерны кирпича/камня/дерева имеют
    тоновую вариацию и шаг, согласованный с 3D PBR; разбор SVG не ломается."""
    sheet = with_kind(with_kind(house, "main", "brick"), "plinth", "stone")
    svg = sheet_svg(sheet, cfg)
    root = ElementTree.fromstring(svg)

    grads = {g.get("id"): g for g in root.iterfind(".//{*}defs/{*}linearGradient")}
    assert GLASS_GRAD_ID in grads
    assert len(grads[GLASS_GRAD_ID].findall("{*}stop")) >= 2

    panes = [n for n in root.iter()
             if "window-pane" in (n.get("class") or "").split()]
    assert panes
    assert all(p.get("fill") == f"url(#{GLASS_GRAD_ID})" for p in panes)

    # Обратная совместимость разбора SVG листа
    parsed = parse_sheet_svg(svg)
    assert len(parsed) == len(sheet.facades)

    # Тоновая вариация в <pattern> для кирпича, камня и дерева (не один плоский прямоугольник)
    for kind in ("brick", "stone", "wood"):
        look = cfg.library.patterns[kind]
        node = hatch.pattern(kind, look, cfg.library.kinds[kind], cfg.library.pattern_darken)
        rects = node.findall("{*}rect")
        assert len(rects) >= 2
        assert any((r.get("fill") or "").startswith("rgba(") for r in rects[1:])

    # Согласованность шага с 3D PBR (`house3d_texture.js`: brick 1.04×0.60, stone 1.20×0.80,
    # metal_roof 1.00×1.00)
    bw, bh = hatch.tile_m(cfg.library.patterns["brick"])
    assert 1.04 / bw == pytest.approx(4.0)
    assert 0.60 / bh == pytest.approx(4.0)
    sw, _ = hatch.tile_m(cfg.library.patterns["stone"])
    assert sw == pytest.approx(1.2)
    mw, mh = hatch.tile_m(cfg.library.patterns["metal_roof"])
    assert (1.0 / mw, 1.0 / mh) == pytest.approx((2.0, 2.0))


def test_2d_whole_sheet_draws_step_walls_on_stepped_u_house(cfg, simple_svg):
    """На ступенчатом П-доме с плоской крышей сводный 2D-вид рисует закрывающие стены перепада
    высот (`step-wall`) от нижнего до верхнего карниза."""
    plan = preprocess(simple_svg(*U_SHAPE), Mode.WITH_OPENINGS, cfg.plan)
    spec = stub.spec_model("A two-storey house with a single-storey wing, flat roof.",
                           cfg.models.spec)
    sheet = pipeline.walls(spec, plan, cfg.plan.parts)
    assert parts.stepped(sheet) and sheet.spec.roof.kind is RoofKind.FLAT

    svg = sheet_svg(sheet, cfg)
    root = ElementTree.fromstring(svg)
    step_polys = [p for p in root.iterfind(".//{*}polygon")
                  if p.get("class") == "step-wall"]
    assert step_polys

    eaves = sorted({r.eaves_m for f in sheet.facades for r in f.runs})
    assert len(eaves) == 2
    z_low, z_high = eaves
    for poly in step_polys:
        pts = [tuple(map(float, pair.split(","))) for pair in (poly.get("points") or "").split()]
        ys = [y for _, y in pts]
        assert min(ys) == pytest.approx(z_low)
        assert max(ys) == pytest.approx(z_high)


def test_2d_stepped_flat_roof_plates_match_each_run_eaves(cfg, simple_svg):
    """На ступенчатом П-доме с плоской крышей плита кровли каждой стены лежит на отметке
    своего участка (`run.eaves_m`), а не висит в воздухе над 1-этажным крылом на высоте 2-го."""
    from genfacade.render.svg import tops

    plan = preprocess(simple_svg(*U_SHAPE), Mode.WITH_OPENINGS, cfg.plan)
    spec = stub.spec_model("A two-storey house with a single-storey wing, flat roof.",
                           cfg.models.spec)
    sheet = pipeline.walls(spec, plan, cfg.plan.parts)
    eaves = sorted({r.eaves_m for f in sheet.facades for r in f.runs})
    z_low, z_high = eaves
    over = tops(sheet, cfg)
    low_sides = [k for k, f in enumerate(sheet.facades)
                 if f.runs and all(abs(r.eaves_m - z_low) < 1e-4 for r in f.runs)]
    assert low_sides
    for k in low_sides:
        roof_ys = [y for poly in over[k].roof for _, y in poly]
        assert roof_ys
        assert min(roof_ys) == pytest.approx(z_low)
        assert max(roof_ys) == pytest.approx(z_low + cfg.sheet.roof.thickness_m)
        assert max(roof_ys) < z_high - 1.0

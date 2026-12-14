"""Свойства формата токенов, шага 5 и разбора дефектных планов (gf#614)."""

import pytest
from hypothesis import given, settings, strategies
from simple_house import SIMPLE

from genfacade.datasets.synthetic import build
from genfacade.plan.genplan_svg import PlanError, parse
from genfacade.plan.preprocess import preprocess
from genfacade.schema import Mode
from genfacade.snap import snap
from genfacade.train import tokens
from genfacade.validate import errors, validate

seeds = strategies.integers(0, 100000)


@settings(max_examples=20, deadline=None)
@given(seed=seeds, mode=strategies.sampled_from(list(Mode)))
def test_tokens_round_trip(rect_cfg, seed, mode):
    sheet = build.sample(seed, rect_cfg).sheet
    words = tokens.answer(sheet, mode, rect_cfg)
    decoded = tokens.decode(words, tokens.bare(sheet), rect_cfg)
    assert tokens.answer(decoded, mode, rect_cfg) == words


@pytest.mark.slow
@settings(max_examples=20, deadline=None)
@given(seed=seeds)
def test_snap_safe_and_idempotent(rect_cfg, seed):
    sheet = build.sample(seed, rect_cfg).sheet
    before = sheet.model_copy(deep=True)
    result = snap(sheet, rect_cfg.checks)
    assert sheet == before
    assert not errors(validate(result, rect_cfg.checks))
    assert snap(result, rect_cfg.checks) == result


coord = strategies.integers(-20, 100)
size = strategies.integers(1, 30)
walls = strategies.lists(strategies.tuples(coord, coord, size, size), max_size=12)


@given(width=strategies.sampled_from(["?", "1.2.3", "", "inf", "NaN", "1e999"]))
def test_bad_svg_number(width):
    with pytest.raises(PlanError):
        parse(f'<svg viewBox="0 0 {width} 120"/>')


@given(rects=walls, base=strategies.sampled_from([
    '<svg viewBox="0 0 120 120"></svg>', SIMPLE.read_text()]))
def test_irregular_plan(cfg, rects, base):
    body = "".join(f'<rect x="{x}" y="{y}" width="{w}" height="{h}"/>'
                   for x, y, w, h in rects)
    svg = base.replace("</svg>", body + "</svg>")
    try:
        plan = preprocess(svg, Mode.BLIND, cfg.plan)
    except PlanError:
        return
    assert plan.sides and plan.scale_m_per_px > 0

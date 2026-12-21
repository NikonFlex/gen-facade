"""gf#855 · generation, «Второй выход в условии и в ответе»."""

import random

import pytest

from genfacade import config, pipeline, snap, validate
from genfacade.datasets import genplan_writer
from genfacade.datasets.genplan_writer import Hole, Opening, PlanDraft, Run
from genfacade.datasets.synthetic import build
from genfacade.datasets.synthetic.house import Look, Scheme
from genfacade.plan.gaps import Axis
from genfacade.plan.preprocess import preprocess
from genfacade.schema import (
    EPS,
    OPENINGS,
    BuildingType,
    ElementClass,
    FixedField,
    HouseSpec,
    Material,
    Mode,
    OpeningKind,
    PaletteRole,
    Roof,
    RoofKind,
)
from genfacade.train import constraints, tokens


def _draft(same_wall, entrance_width):
    # Обе наружные двери отмечены створкой. Препроцессор выбирает вход по ширине.
    entry = Opening(7.03, entrance_width, Hole.ENTRANCE)
    outlet = Opening(1.03, 1.30, Hole.ENTRANCE)
    window = Opening(4.01, 1.5, Hole.WINDOW)
    runs = (
        Run(Axis.X, 0, 0, 14, (outlet, entry) if same_wall else (entry,)),
        Run(Axis.X, 9.8, 0, 14, (window,) if same_wall else (outlet, window)),
        Run(Axis.Y, 0, 0.2, 9.8),
        Run(Axis.Y, 13.8, 0.2, 9.8),
    )
    return PlanDraft(14, 10, 0.2, runs)


def _reference(svg, cfg):
    plan = preprocess(svg, Mode.WITH_OPENINGS, cfg.plan)
    spec = HouseSpec(
        building_type=BuildingType.COTTAGE,
        floors=1,
        floor_heights_m=[3],
        plinth_m=0,
        eaves_m=3,
        roof=Roof(kind=RoofKind.FLAT),
        materials=[
            Material(id=PaletteRole.MAIN, kind="plaster", color="#eeeeee"),
            Material(id=PaletteRole.TRIM, kind="plaster", color="#dddddd"),
        ],
    )
    look = Look(2.2, 0.15, 1.4, 1.1, False, Scheme.PLAIN, 0.6, False, None, None)
    sheet = build.lay_out(pipeline.walls(spec, plan), look, cfg, random.Random(33000))  # noqa: S311
    # Вход на общей стене должен узнаваться и после перестановки элементов.
    sheet.facades[0].elements.sort(key=lambda e: e.x_m)
    return sheet


def _guard(walls, mode, answer, cfg):
    vocab = tokens.vocabulary(cfg)
    guard = constraints.guard(walls, mode, constraints.Vocab(vocab), cfg)
    assert guard is not None
    for word in answer[1:]:
        index = vocab.index(word)
        assert index not in guard.banned(), word
        guard.step(index)
    assert guard.grammar.done


def _openings(sheet):
    return sorted(
        (f.side.index, e.cls, e.floor, e.x_m, e.w_m, e.fixed)
        for f in sheet.facades
        for e in f.elements
        if e.cls in OPENINGS
    )


@pytest.mark.parametrize("same_wall", [True, False])
@pytest.mark.parametrize("mode", list(Mode))
def test_outlet_is_free_only_in_blind_mode(same_wall, mode):
    cfg = config.load()
    svg = genplan_writer.svg(_draft(same_wall, 0.90), cfg.synthetic.canvas)
    sheet = _reference(svg, cfg)
    original = sheet.model_copy(deep=True)
    actual = pipeline.walls(sheet.spec, preprocess(svg, mode, cfg.plan))
    assert tokens.given_sides(tokens.bare(sheet), mode) == actual
    condition = tokens.condition(sheet, mode, cfg)
    assert condition == tokens.condition(actual, mode, cfg)
    assert condition.count(tokens.tok(OpeningKind.DOOR)) == int(mode is Mode.WITH_OPENINGS)
    answer = tokens.answer(sheet, mode, cfg)
    _guard(actual, mode, answer, cfg)
    decoded = tokens.decode(answer, actual, cfg)
    result = snap.snap(decoded, cfg.checks)
    assert sheet == original
    assert not validate.validate(result, cfg.checks)
    assert len(_openings(sheet)) == 3
    for before, after in zip(_openings(sheet), _openings(result), strict=True):
        assert before[:3] == after[:3]
        entry = before[1] is ElementClass.DOOR and abs(before[4] - 0.90) <= EPS
        fixed = mode is Mode.WITH_OPENINGS or entry
        assert after[5] == ([FixedField.X, FixedField.W] if fixed else [])
        assert before[3:5] == pytest.approx(after[3:5], abs=EPS if fixed else cfg.tokens.grid_m)


def test_wrong_entrance_scale_is_detectable():
    cfg = config.load()
    draft = _draft(False, 1.22)
    svg = genplan_writer.svg(draft, cfg.synthetic.canvas)
    for mode in Mode:
        parsed = preprocess(svg, mode, cfg.plan)
        assert parsed.sides[0].length_m == pytest.approx(14 * 0.90 / 1.22)
        assert abs(parsed.sides[0].length_m - draft.width_m) > 0.01

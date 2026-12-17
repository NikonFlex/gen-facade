"""Высоты участков одной этажности при сборке и отказ на оставшемся браке (gf#678)."""

import json
from pathlib import Path

import pytest

from genfacade import pipeline, schema
from genfacade.metrics import realtest
from genfacade.models import stub
from genfacade.models.stub import ModelError
from genfacade.snap import PLAN_CLASS
from genfacade.train.tokens import Answer
from genfacade.unfold import unfold
from genfacade.validate import errors, validate

LOW, HIGH, SPLIT, TOTAL = 2.95, 3.7, 4.70, 15.02


def _run(x0, x1, part, eaves):
    return schema.WallRun(x0_m=x0, x1_m=x1, part=part, floors=1, eaves_m=eaves)


def _side(index, length, orientation, openings=()):
    return schema.Side(
        index=index, length_m=length, orientation=orientation, openings=list(openings),
        has_entrance=any(o.kind is schema.OpeningKind.ENTRANCE for o in openings))


@pytest.fixture
def stepped(cfg):
    """Одноэтажный дом: низкая часть 2,95 м с дверью плана 0,60–2,65 м и высокая 3,70 м."""
    spec = stub.spec_model("", cfg.models.spec).model_copy(update={
        "floors": 1, "floor_heights_m": [3.1], "plinth_m": 0.6, "eaves_m": HIGH})
    high = TOTAL - SPLIT
    facades = [
        schema.SideFacade(
            side=_side(0, TOTAL, (0, -1), [schema.Opening(
                kind=schema.OpeningKind.ENTRANCE, x_m=0.6, width_m=2.05)]),
            runs=[_run(0, SPLIT, 1, LOW), _run(SPLIT, TOTAL, 0, HIGH)]),
        schema.SideFacade(side=_side(1, 8.0, (1, 0)), runs=[_run(0, 8.0, 0, HIGH)]),
        schema.SideFacade(side=_side(2, TOTAL, (0, 1)),
                          runs=[_run(0, high, 0, HIGH), _run(high, TOTAL, 1, LOW)]),
        schema.SideFacade(side=_side(3, 5.0, (-1, 0)), runs=[_run(0, 5.0, 1, LOW)]),
    ]
    return unfold(schema.FacadeSheet(spec=spec, facades=facades))


def _model_sheet(sub, tall=False):
    walls = []
    for f in sub.facades:
        length, spec = f.side.length_m, sub.spec
        p, e = spec.plinth_m, spec.eaves_m
        elements = []
        for k, o in enumerate(f.side.openings):
            cls = PLAN_CLASS[o.kind]
            door = cls is schema.ElementClass.DOOR
            elements.append(schema.Element(id=f"o{k}", cls=cls, x_m=o.x_m, w_m=o.width_m,
                y_m=p if door else p + 0.9, h_m=2.05 if door else 1.2,
                floor=1, fixed=[schema.FixedField.X, schema.FixedField.W]))
        elements.append(schema.Element(id=f"c{f.side.index}", cls=schema.ElementClass.CORNICE,
            x_m=0.0, y_m=e - 0.2, w_m=length, h_m=0.2, floor=spec.floors))
        if tall:
            elements.append(schema.Element(id=f"w{f.side.index}", cls=schema.ElementClass.WINDOW,
                x_m=length - 1.1, y_m=2.8, w_m=0.6, h_m=0.4, floor=1))
        zones = [
            schema.MaterialZone.rect(schema.ZoneRole.PLINTH, schema.PaletteRole.PLINTH,
                                     (0, 0, length, p)),
            schema.MaterialZone.rect(schema.ZoneRole.MAIN, schema.PaletteRole.MAIN,
                                     (0, p, length, e)),
            schema.MaterialZone.rect(schema.ZoneRole.BAND, schema.PaletteRole.ACCENT,
                                     (0, e - 0.85, length, e - 0.6)),
        ]
        walls.append(f.model_copy(update={"elements": elements, "zones": zones}))
    return sub.model_copy(update={"facades": walls})


class Fake:
    path = Path("fake-run-heights")

    def __init__(self, tall=False):
        self.calls, self.tall = 0, tall

    def prompt(self, bare, mode, cfg):
        return bare

    def answers(self, prompt, bare, seed, cfg, n):
        assert prompt is bare and not any(w.runs for w in bare.facades)
        self.calls += n
        return [Answer([], _model_sheet(bare, self.tall)) for _ in range(n)]

    def redo(self, prompt, bare, old, wall, seed, cfg):
        return self.answers(prompt, bare, seed, cfg, 1)[0]


def _middle(e):
    return e.x_m + e.w_m / 2


def _zone_middle(z):
    xs = [x for x, _ in z.shape]
    return (min(xs) + max(xs)) / 2


def _cornice(south, run):
    return next(e for e in south.elements if e.cls is schema.ElementClass.CORNICE
                and run.x0_m <= _middle(e) <= run.x1_m)


def test_same_storey_heights_level_cornice_zones_and_keep_opening(cfg, stepped):
    made = pipeline.layout(stepped, pipeline.PlanRun(plan="heights", text=""), cfg, Fake())
    assert not errors(validate(made.sheet, cfg.checks)), made.violations
    south = made.sheet.facades[0]
    low, high = south.runs
    low_c, high_c = _cornice(south, low), _cornice(south, high)
    assert (low_c.x_m, low_c.w_m) == (pytest.approx(low.x0_m), pytest.approx(low.x1_m - low.x0_m))
    assert (low_c.y_m, low_c.y_m + low_c.h_m) == (pytest.approx(LOW - 0.2), pytest.approx(LOW))
    assert (high_c.y_m, high_c.y_m + high_c.h_m) == (
        pytest.approx(HIGH - 0.2), pytest.approx(HIGH))
    roles = (schema.ZoneRole.MAIN, schema.ZoneRole.BAND)
    low_zones = [z for z in south.zones if z.role in roles
                 and low.x0_m <= _zone_middle(z) <= low.x1_m]
    assert {z.role for z in low_zones} == set(roles)
    assert all(max(y for _, y in z.shape) <= LOW + schema.EPS for z in low_zones)
    main = next(z for z in low_zones if z.role is schema.ZoneRole.MAIN)
    assert max(y for _, y in main.shape) == pytest.approx(LOW)
    [door] = [e for e in south.elements if e.cls is schema.ElementClass.DOOR]
    assert (door.x_m, door.w_m, door.y_m, door.y_m + door.h_m) == (
        pytest.approx(0.6), pytest.approx(2.05), pytest.approx(0.6), pytest.approx(2.65))
    assert set(door.fixed) == {schema.FixedField.X, schema.FixedField.W}


def test_remaining_assembly_defect_refuses_with_trace_and_realtest(cfg, stepped, tmp_path):
    model = Fake(tall=True)
    with pytest.raises(ModelError) as refused:
        pipeline.layout(stepped, pipeline.PlanRun(plan="heights", text=""), cfg, model)
    assert refused.value.code is schema.Refusal.MODEL_NO_ANSWER
    assert schema.Rule.OUTSIDE.value in str(refused.value)
    assert any(schema.Rule.OUTSIDE.value in str(a) for a in refused.value.attempts)
    assert model.calls <= cfg.models.layout.attempts
    again = Fake(tall=True)
    realtest.answers({"house": stepped}, schema.Mode.WITH_OPENINGS, cfg, tmp_path, again)
    got = json.loads((tmp_path / "house.json").read_text())
    assert got[realtest.REFUSED]["code"] == schema.Refusal.MODEL_NO_ANSWER
    assert any(schema.Rule.OUTSIDE.value in str(a) for a in got["attempts"])
    assert "facades" not in got and again.calls <= cfg.models.layout.attempts


def test_stub_records_violations_without_retry(cfg, stepped, monkeypatch):
    calls = []

    def stub_layout(sheet, ctx):
        calls.append(sheet.spec.floors)
        return _model_sheet(sheet, tall=True)

    monkeypatch.setattr(stub, "layout_all", stub_layout)
    made = pipeline.layout(stepped, pipeline.PlanRun(plan="heights", text=""), cfg)
    assert calls == [1]
    assert made.layout["model"] == "stub" and made.layout["attempts"] == []
    assert any(v.rule is schema.Rule.OUTSIDE for v in errors(made.violations))


def test_higher_run_without_cornice_extends_main_only(cfg, stepped):
    from genfacade import levels

    original = _model_sheet(stepped)
    wall = original.facades[1]
    wall.runs[0].eaves_m = 4.2
    wall.elements.clear()
    result = levels.run_levels(original, cfg.checks)
    changed = result.facades[1]
    assert not changed.elements
    main = next(z for z in changed.zones if z.role is schema.ZoneRole.MAIN)
    assert max(y for _, y in main.shape) == pytest.approx(4.2)
    assert changed.zones[::2] == wall.zones[::2]
    assert result.facades[3].side == original.facades[3].side


def _experiment(cfg):
    opts = {"window_repair": True, "measure_layout": True, "attempts": 1}
    layout = cfg.models.layout.model_copy(update=opts)
    return cfg.model_copy(update={"models": cfg.models.model_copy(update={"layout": layout})})


class Collision(Fake):
    def answers(self, prompt, bare, seed, cfg, n):
        answers = super().answers(prompt, bare, seed, cfg, n)
        for answer in answers:
            answer.sheet.facades[0].elements.append(schema.Element(
                id="free", cls=schema.ElementClass.WINDOW, x_m=2.2, w_m=1.0,
                y_m=1.35, h_m=1.0, floor=1))
        return answers


def test_repaired_part_rechecks_assembled_svg(cfg, stepped, monkeypatch):
    cfg = _experiment(cfg)
    req = pipeline.PlanRun(plan="assembly", text="")
    # Исходная фикстура проверяет только уровни и не образует замкнутого обхода.
    with pytest.raises(ModelError) as malformed:
        pipeline.layout(stepped, req, cfg, Collision())
    assert schema.Rule.SVG_PARSE.value in str(malformed.value.attempts[-1])
    east, west = stepped.facades[1], stepped.facades[3]
    east.side = _side(1, 8.0, (-1, 0))
    west.side = _side(3, 8.0, (1, 0))
    west.runs = [_run(0, 8.0, 1, LOW)]
    stepped = unfold(stepped)
    ok = pipeline.layout(stepped, req, cfg, Collision())
    assert ok.layout["attempts"][0]["repair"]["accepted_steps"] == 1
    monkeypatch.setattr(pipeline, "sheet_svg", lambda *args, **kwargs: "<broken")
    model = Collision()
    with pytest.raises(ModelError) as caught:
        pipeline.layout(stepped, req, cfg, model)
    assert model.calls == 1
    assert schema.Rule.SVG_PARSE.value in str(caught.value.attempts[-1])


def test_failure_of_later_part_keeps_earlier_attempts(cfg, stepped, monkeypatch, tmp_path):
    from genfacade import parts
    from genfacade.token_error import TokenError

    groups = parts.sub_sheets(stepped)
    monkeypatch.setattr(parts, "sub_sheets", lambda _: {**groups, 2: groups[1]})

    class Partial(Collision):
        def answers(self, *args):
            if self.calls:
                return [TokenError("обрыв второй части")]
            return super().answers(*args)

    realtest.answers({"parts": stepped}, schema.Mode.WITH_OPENINGS, _experiment(cfg),
                     tmp_path / "answers", Partial())
    stats = json.loads((tmp_path / "answers.measure.json").read_text())["parts"]
    assert stats["calls"] == len(stats["attempts"]) == 2
    assert stats["attempts"][0]["repair"]["accepted_steps"] == 1
    assert "обрыв второй части" in stats["attempts"][1]["error"]


OPENING_LOW, OPENING_HIGH, OPENING_SPLIT, OPENING_TOTAL = 2.6, 3.7, 4.70, 15.02
OPENING_RUN = 8.0


def _opening_bare(cfg):
    spec = stub.spec_model("", cfg.models.spec).model_copy(update={
        "floors": 1, "floor_heights_m": [3.1], "plinth_m": 0.6, "eaves_m": OPENING_HIGH})
    high = OPENING_TOTAL - OPENING_SPLIT
    plan = schema.Opening(kind=schema.OpeningKind.WINDOW, x_m=6.0, width_m=1.0)
    facades = [
        schema.SideFacade(
            side=_side(0, OPENING_TOTAL, (0, -1), [plan]),
            runs=[_run(0, OPENING_SPLIT, 1, OPENING_LOW),
                  _run(OPENING_SPLIT, OPENING_TOTAL, 0, OPENING_HIGH)]),
        schema.SideFacade(side=_side(1, OPENING_RUN, (-1, 0)),
                          runs=[_run(0, OPENING_RUN, 0, OPENING_HIGH)]),
        schema.SideFacade(
            side=_side(2, OPENING_TOTAL, (0, 1)),
            runs=[_run(0, high, 0, OPENING_HIGH), _run(high, OPENING_TOTAL, 1, OPENING_LOW)]),
        schema.SideFacade(side=_side(3, OPENING_RUN, (1, 0)),
                          runs=[_run(0, OPENING_RUN, 1, OPENING_LOW)]),
    ]
    return unfold(schema.FacadeSheet(spec=spec, facades=facades))


def opening_model(sub):
    """Ответ модели по частям: окно 1,10–2,80 с подоконником и дверь 0,60–2,70 в низком участке."""
    base = _model_sheet(sub)
    first = base.facades[0]
    extra = [
        schema.Element(id="w", cls=schema.ElementClass.WINDOW, x_m=1.0, y_m=1.10,
                       w_m=1.0, h_m=1.70, floor=1),
        schema.Element(id="s_w", cls=schema.ElementClass.SILL, x_m=0.95, y_m=1.04,
                       w_m=1.10, h_m=0.06, floor=1, parent="w"),
        schema.Element(id="d", cls=schema.ElementClass.DOOR, x_m=3.0, y_m=0.60,
                       w_m=0.90, h_m=2.10, floor=1),
    ]
    walls = [first.model_copy(update={"elements": [*first.elements, *extra]}),
             *base.facades[1:]]
    return base.model_copy(update={"facades": walls})


def opening_case(cfg):
    """Ступенчатый дом 2,60/3,70 м: ответ модели по частям и собранный лист после уровней."""
    from genfacade import levels, parts

    bare = _opening_bare(cfg)
    floors, (sub, pcs) = next(iter(parts.sub_sheets(bare).items()))
    raw = opening_model(sub)
    assembled = levels.run_levels(parts.merge(bare, {floors: raw}, {floors: pcs}), cfg.checks)
    return bare, raw, assembled

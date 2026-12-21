"""Проверка счётчика совпадений gf#860, включая удаление всех окон."""

from types import SimpleNamespace

from genfacade.schema import ElementClass
from tools.hybrid.gf40.transfer import matches


def example(*sides):
    window = SimpleNamespace(cls=ElementClass.WINDOW, x_m=1, y_m=1, w_m=1, h_m=1)
    return SimpleNamespace(facades=[
        SimpleNamespace(side=SimpleNamespace(index=i), elements=[window] * n)
        for i, n in enumerate(sides)
    ])


def test_one_pair_per_window_and_same_side():
    assert matches(example(2, 1), example(1, 0), ElementClass.WINDOW) == (1, 1, 3)
    assert matches(example(1, 0), example(0, 1), ElementClass.WINDOW) == (0, 1, 1)
    assert matches(example(2), None, ElementClass.WINDOW) == (0, 0, 2)


def test_tool_preserves_geometry_and_measures_holes(tmp_path):
    from tools.hybrid.gf40 import envelope

    ctx = envelope.prepare(tmp_path)
    for name in ("h02", "h04"):
        for task in envelope.briefs(ctx, name):
            valid = envelope.assess(task, task.witness)
            assert valid["success"] and valid["area"] > 0
            assert not envelope.assess(task, {})["success"]
            wrong = dict(task.witness, accent=task.witness["main"])
            assert not envelope.assess(task, wrong)["success"]
            assert not envelope.assess(task, dict(task.witness, anchor="ZZ"))["success"]
            modified = task.base.model_copy(deep=True)
            modified.facades[0].elements.pop(0)
            assert not envelope.preserved(task.base, modified)


def test_reverse_walk_keeps_window_in_living_room(tmp_path):
    from tools.hybrid.gf40 import envelope

    ctx = envelope.prepare(tmp_path)
    _, task = envelope.briefs(ctx, "h15")
    assert [side for side, _, role in task.anchors.values() if role == "living"] == [1, 2, 2, 3]


def test_feedback_contains_measurements_only_and_preserves_best(tmp_path):
    from tools.hybrid.gf40 import agent, envelope

    task = next(envelope.briefs(envelope.prepare(tmp_path), "h02"))
    assert task.witness["anchor"] in agent.question(task)
    sample = agent.record(task, task.witness)
    assert "criteria" not in agent.feedback([sample])
    assert "12.84" in agent.feedback([sample])
    rejected = agent.record(task, {})
    assert agent.best([sample, rejected]) == sample
    assert agent.parse('{"main":"wood"} trailing') is None


def test_solver_never_changes_semantics_and_critic_gets_no_json_instruction(tmp_path):
    from tools.hybrid.gf40 import agent, envelope

    task = next(envelope.briefs(envelope.prepare(tmp_path), "h04"))
    first = agent.record(task, dict(task.witness, margin=80))
    choices = agent.search(task, first)
    assert 1 < len(choices) <= 4 and choices[-1]["success"]
    assert all(t["action"]["anchor"] == first["action"]["anchor"] for t in choices)
    assert "Верни полный JSON" not in agent.review_prompt(task, [first])
    assert len(agent.search(task, agent.record(task, {}))) == 1


def test_novelty_rejects_mirror_and_close_neighbour():
    from tools.hybrid.gf40.generalize import distant

    square = [(0, 0), (10, 0), (10, 10), (0, 10)]
    assert not distant(square, [square[::-1]])
    assert not distant([(0, 0), (10, 0), (10, 9.6), (0, 9.6)], [square])
    assert distant([(0, 0), (10, 0), (10, 6), (0, 6)], [square])


def test_critic_flip_requires_opposite_letters():
    from tools.hybrid.gf40.vision import label

    assert label("A", False) and label("B", True)
    assert not label("A", True) and not label("B", False)
    assert label("A or B", True) is None


def test_pair_order():
    from PIL import Image

    from tools.hybrid.gf40.vision import stack

    pair = stack(Image.new("RGB", (4, 2), "red"), Image.new("RGB", (4, 2), "blue"))
    assert pair.size == (4, 4)
    assert pair.getpixel((1, 0)) == (255, 0, 0)
    assert pair.getpixel((1, 3)) == (0, 0, 255)


def test_selector_has_no_access_to_secret():
    from tools.hybrid.gf40.report import select

    trial = dict(safe=True, criteria=dict(area=True), success=False)
    assert select([trial, dict(trial, success=True)]) == trial
    assert select([dict(trial, safe=False)]) is None


def test_selector_breaks_ties_numerically():
    from tools.hybrid.gf40.pipeline import resolve

    points = {k: (0, SimpleNamespace(w_m=w), "kitchen")
              for k, w in (("P10", 2.), ("P3", 2.), ("P1", 1.))}
    assert resolve(points, "kitchen") == "P3"
    assert resolve(points, "living") is None


def test_function_format_excludes_opening_ids():
    from tools.hybrid.gf40.pipeline import FUNCTION

    assert "P..." not in FUNCTION
    assert "kitchen" in FUNCTION


def test_lexicon_handles_order():
    from tools.hybrid.gf40.language import lexicon

    assert lexicon("У входа дерево, фон — кирпич. На всех окнах без делений.") == dict(
        main="brick", accent="wood", grid="none", anchor="entry")


def test_lexicon_separates_request_from_glossary():
    from tools.hybrid.gf40.language import lexicon

    text = "Кухню выдели деревом, дом кирпичный. Без делений.\nВысота стен 3 м. entry=главный вход"
    assert lexicon(text)["anchor"] == "kitchen"


def test_floor_by_height_instead_of_generated_label(tmp_path):
    from tools.hybrid.gf40.envelope import briefs, prepare
    from tools.hybrid.gf40.measure import subset

    task = next(briefs(prepare(tmp_path), "h02"))
    sheet = task.base.model_copy(deep=True)
    for f in sheet.facades:
        for e in f.elements:
            if e.cls == ElementClass.WINDOW:
                e.floor = 2
    assert any(e.cls == ElementClass.WINDOW for f in subset(sheet, 1).facades for e in f.elements)


def test_conflict_detected_without_expected_answer():
    from tools.hybrid.gf40.language import conflict

    a = dict(main="wood", accent="metal", anchor="P4", grid="none", margin=80)
    assert not conflict(a, dict(a, margin=45))
    assert conflict(a, dict(a, main="metal", accent="wood"))
    assert conflict(a, None)

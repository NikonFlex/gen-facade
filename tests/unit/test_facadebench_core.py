"""evaluation: Метрики одной командой, независимая оценка."""

import json
from pathlib import Path

import pytest

from facadebench import Check, Outcome, Status, evaluate
from facadebench.core import House, Task


def example():
    return {
        "width": 10,
        "height": 6,
        "elements": [
            {"id": "w", "type": "window", "x": 1, "y": 1, "width": 1, "height": 1},
            {"id": "w2", "type": "window", "x": 3, "y": 1, "width": 1, "height": 1},
            {"id": "d", "type": "door", "x": 5, "y": 0, "width": 1, "height": 2},
        ],
    }


def test_extension_is_local(tmp_path: Path):
    wall = example()
    before = evaluate(wall).to_dict()
    custom = Check(
        "count",
        "custom",
        "Стены",
        "шт",
        lambda ctx: Outcome(Status.INFO, len(ctx.house.walls)),
        version="2",
    )
    report = evaluate(wall, extra=[custom])
    assert report.checks["count"].value == 1
    assert report.to_dict()["checks"]["count"]["version"] == "2"
    assert evaluate(wall).to_dict() == before
    assert report.checks["window_count"].value == 2
    with pytest.raises(ValueError):
        evaluate(wall, extra=[custom, custom])
    with pytest.raises(ValueError):
        evaluate(wall, metrics=["typo"])
    out = tmp_path / "demo.html"
    evaluate(dict(wall, id="<script>BAD</script>")).save_html(out)
    assert "<script>BAD" not in out.read_text()
    json.dumps(before, allow_nan=False)


@pytest.mark.parametrize("bad", [0, -1, float("inf"), float("nan")])
def test_bad_width(bad):
    with pytest.raises(ValueError):
        House(walls=[dict(example(), width=bad, id="a")])


def test_missing_empty_and_complete():
    t = Task(min_windows=1, min_doors=1)
    wall = example()
    assert evaluate(wall, task=t).status == Status.PASS
    assert evaluate(dict(wall, elements=[]), task=t).status == Status.FAIL
    assert evaluate(dict(wall, elements=None), task=t).status == Status.UNKNOWN
    assert (
        evaluate(dict(wall, elements=[], known=["door"]), task={"min_windows": 1}).status
        == Status.UNKNOWN
    )
    assert evaluate(wall).status == Status.UNKNOWN
    assert evaluate(wall, task=t, metrics=["composition"]).status != Status.PASS


def test_openings_match_only_once():
    mark = {"wall": "a", "type": "window", "x": 1, "width": 1}
    wall = dict(example(), id="a")
    wall["elements"][0]["floor"] = 1
    assert evaluate(wall, task={"openings": [mark]}).status == Status.PASS
    assert evaluate(wall, task={"openings": [mark, mark]}).status == Status.FAIL
    assert evaluate(wall, task={"sides": ["a", "b"]}).status == Status.FAIL
    assert evaluate(wall, task={"min_windows": 3}).status == Status.FAIL


def test_rows_and_partial_assignment():
    wall = dict(example(), id="a")
    wall["elements"].append(dict(wall["elements"][1], id="w3", x=8))
    assert evaluate(wall).checks["window_rhythm"].status == Status.UNKNOWN
    for elem in wall["elements"]:
        elem["floor"] = 1
    r = evaluate(wall).checks
    assert r["window_rhythm"].value > 0
    assert r["head_spread"].value == 0
    assert r["glazing"].value == pytest.approx(3 / 60)
    wall["elements"][-1]["y"] += 0.1
    assert evaluate(wall).checks["head_spread"].value > 0
    assert (
        evaluate(
            wall,
            task={
                "openings": [{"wall": "a", "type": "window", "x": 1, "width": 1}],
                "unit": "relative",
            },
        ).status
        == Status.UNKNOWN
    )


def test_task_appearance():
    task = dict(
        roof="gable",
        terrace=True,
        plinth=False,
        materials=["stone"],
        required=["door"],
        forbidden=["garage_door"],
    )
    house = dict(walls=[example()], roof="flat", plinth=0)
    checks = evaluate(house, task=task).checks
    assert checks["task_roof"].status == Status.FAIL
    assert checks["task_terrace"].status == Status.UNKNOWN
    assert checks["task_plinth"].status == Status.PASS
    assert checks["task_materials"].status == Status.UNKNOWN
    assert checks["task_elements"].status == Status.PASS
    assert evaluate(house, task={"style": "modern"}).status == Status.UNKNOWN


def test_unknown_gable():
    wall = dict(example(), outline_complete=False)
    wall["elements"][1]["y"] = 6.1
    checks = evaluate(wall).checks
    assert checks["wall_bounds"].status == Status.UNKNOWN
    assert checks["glazing"].status == Status.UNKNOWN
    wall["elements"][1]["x"] = -0.5
    assert evaluate(wall).checks["wall_bounds"].status == Status.FAIL


def test_empirical_reference():
    from facadebench import reference_checks

    wall = example()
    empty = dict(wall, elements=[])
    metrics = reference_checks([empty, wall], name="demo")
    r = evaluate(wall, extra=metrics)
    assert r.checks["glazing_percentile"].value == 75
    assert r.checks["head_spread_percentile"].status == Status.UNKNOWN
    assert r.status == Status.UNKNOWN
    with pytest.raises(ValueError):
        reference_checks([], name="empty")


def test_no_certification_by_extension():
    custom = Check("extra", "requirements", "Дополнение", "", lambda _: Outcome(Status.PASS))
    assert evaluate(example(), extra=[custom]).status == Status.UNKNOWN

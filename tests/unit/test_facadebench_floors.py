"""evaluation: Метрики одной командой, обязательные этажи и повтор профиля."""

import json

import pytest

from facadebench import Status, Task, evaluate
from facadebench.cli import compare, main

DEMAND = {"window_floors": [1, 2]}
OLD = "0.1.0"


def house(level=1, y=1):
    a = dict(id="left", type="window", floor=1, x=1, y=1, width=1, height=1)
    b = dict(a, id="right", x=5, y=y, floor=level)
    return dict(floors=2, walls=[dict(width=8, height=6, id="street", elements=[a, b])])


def test_required_floor_is_not_implied_by_floor_count():
    report = evaluate(house(), task={"min_windows": 1})
    c = report.checks["window_floor_coverage"]
    assert c.value == 0.5 and c.status == Status.INFO
    assert report.status == Status.PASS
    assert evaluate(house(), task={"window_floors": [1]}).status == Status.PASS
    failed = evaluate(house(), task=DEMAND)
    assert failed.status == Status.FAIL
    coverage = failed.checks["window_floor_coverage"]
    assert coverage.value == 0.5 and "2" in coverage.issues[0].message
    assert evaluate(house(2, 4), task=DEMAND).status == Status.PASS
    assert evaluate(house(3, 5), task=DEMAND).status == Status.FAIL


def test_unknown_does_not_count_as_missing():
    unknown = house(None)
    assert evaluate(unknown, task=DEMAND).status == Status.UNKNOWN
    unknown["walls"][0]["elements"] = None
    assert evaluate(unknown, task=DEMAND).status == Status.UNKNOWN
    unknown["walls"][0]["elements"] = []
    assert evaluate(unknown, task=DEMAND).status == Status.FAIL
    assert (
        evaluate({"width": 1, "height": 3, "elements": []}).checks["window_floor_coverage"].status
        == Status.UNKNOWN
    )


def test_geometric_floor_check_and_gable():
    task = dict(DEMAND, floor_edges=[0, 3, 6])
    report = evaluate(house(2, 1), task=task)
    assert report.status == Status.FAIL
    check = report.checks["window_floor_positions"]
    assert check.issues[0].elements == ("right",)
    assert check.issues[0].wall == "street"
    assert report.checks["window_floor_coverage"].value == 0.5
    assert evaluate(house(2, 2.5), task=task).status == Status.PASS
    assert evaluate(house(2, 4), task=dict(task, unit="relative")).status == Status.UNKNOWN
    assert evaluate(house(None, 4), task=task).status == Status.UNKNOWN
    for y, expected in [(5.0, Status.FAIL), (5.4, Status.PASS)]:
        check = evaluate(house(3, y), task=task).checks["window_floor_positions"]
        assert check.status == expected
    gable = house(3, 6.1)
    gable["walls"][0]["outline"] = [[0, 0], [8, 0], [8, 6], [4, 10], [0, 6]]
    result = evaluate(gable, task=task)
    assert result.checks["window_floor_positions"].status == Status.PASS
    assert result.checks["window_floor_coverage"].status == Status.FAIL


@pytest.mark.parametrize(
    "bad",
    [
        dict(window_floors=[1, 1]),
        dict(window_floors=[0]),
        dict(window_floors=[1, 3], floors=2),
        dict(floor_edges=[0]),
        dict(floor_edges=[0, 3, 3]),
        dict(floor_edges=[3, 0]),
        dict(floor_edges=[0, 3], floors=2),
        dict(floor_edges=[0, 3], window_floors=[2]),
        dict(window_floors=[1], forbidden=["window"]),
    ],
)
def test_bad_request(bad):
    with pytest.raises(ValueError):
        Task.model_validate(bad)


def test_old_profile_and_batch(tmp_path):
    tasks, answers = tmp_path / "t", tmp_path / "a"
    tasks.mkdir()
    answers.mkdir()
    for i in ("1", "2"):
        (tasks / f"{i}.json").write_text('{"min_windows":1}')
        (answers / f"{i}.json").write_text(json.dumps(house()))
    old = compare([answers], tasks, profile=OLD)
    assert old["profile"] == "facadebench/0.1.0"
    assert len(old["methods"]["a"]["metrics"]) == 32
    assert old["methods"]["a"]["counts"] == {"PASS": 2}
    (tasks / "2.json").write_text(json.dumps(DEMAND))
    with pytest.raises(ValueError):
        compare([answers], tasks, profile=OLD)
    with pytest.raises(ValueError):
        evaluate(house(), profile="0.9.9")
    new = compare([answers], tasks)
    assert new["profile"] == "facadebench/0.2.1"
    assert new["methods"]["a"]["counts"] == {"PASS": 1, "FAIL": 1}
    html = tmp_path / "page.html"
    main(["evaluate", str(answers / "1.json"), "--profile", OLD, "--html", str(html)])
    assert old["profile"] in html.read_text()
    evaluate(house(), task=DEMAND).save_html(html)
    assert "Этаж 2" in html.read_text()


def test_full_profile_and_reference():
    from facadebench import reference_checks

    sample = house(2, 4)
    sample["walls"].append(dict(id="yard", width=8, height=6, elements=[]))
    sample["walls"][0]["elements"].append(
        dict(type="sill", parent="left", x=1, y=0.9, width=1, height=0.1)
    )
    checks = evaluate(sample, task=DEMAND).checks
    assert checks["sill_coverage"].value == checks["window_wall_share"].value == 0.5
    assert checks["upper_window_share"].value == 0.5
    assert len(reference_checks([sample], name="training", profile=OLD)) == 6
    refs = reference_checks([sample], name="training")
    assert evaluate(sample, extra=refs).checks["window_wall_share_percentile"].value == 50
    assert "sill_coverage_percentile" in evaluate(sample, extra=refs).checks
    with pytest.raises(ValueError):
        reference_checks([sample], name="train", profile="1")


def test_floor_controls_do_not_silently_disappear(tmp_path):
    with pytest.raises(ValueError):
        evaluate(house(), task={"floor_edges": [0, 3, 6]}, profile=OLD)
    one = house()
    one["walls"][0]["elements"] = []
    check = evaluate(one, task={"floor_edges": [0, 3, 6]}).checks
    assert check["window_floor_positions"].status == Status.NOT_APPLICABLE
    assert check["window_floor_coverage"].value == 0
    assert evaluate(house(None), task={"floors": 2}).status == Status.PASS
    assert (
        evaluate(house(None), task={"floors": 2}).checks["window_floor_coverage"].status
        == Status.UNKNOWN
    )

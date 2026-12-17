"""evaluation, Метрики одной командой — описательные показатели оконных рядов."""

import pytest

from facadebench.core import Context, Element, House, Status, Task, Wall
from facadebench.distribution import CHECKS


def window(name, center, floor=1, width=1):
    return Element(
        id=name,
        type="window",
        x=center - width / 2,
        y=3 * (floor or 1) - 2,
        width=width,
        height=1,
        floor=floor,
    )


def wall(elements, name="street", width=100, known=None):
    return Wall(id=name, width=width, height=9, elements=elements, known=known)


def measure(*walls):
    ctx = Context(House(walls=list(walls)), Task())
    assert all(not c.hard and c.group == "composition" for c in CHECKS)
    return {c.id: c.compute(ctx) for c in CHECKS}


def test_blind_side_and_length_weighting():
    windows = [window("first", 10), window("second", 20, floor=2)]
    result = measure(wall(windows), wall([], "back", 300))
    assert result["window_wall_share"].value == 0.5
    assert result["upper_window_share"].value == 0.5
    assert result["window_concentration"].value == 0.75
    assert all(check.status == Status.INFO for check in result.values())
    back = wall([window("a", 10)], "back", 50)
    assert measure(back, wall(windows))["window_concentration"].value == 0
    assert measure(back)["window_concentration"].status == Status.NOT_APPLICABLE


def test_empty_is_not_unknown():
    result = measure(wall([], known=["window"]))
    share = result.pop("window_wall_share")
    assert share.status == Status.INFO and share.value == 0
    assert all(m.status == Status.NOT_APPLICABLE and m.value is None for m in result.values())


@pytest.mark.parametrize("unknown", [wall(None), wall([], known=["door"])])
def test_one_missing_wall_prevents_reporting_partial_houses(unknown):
    result = measure(unknown, wall([window("b", 50)], "back"))
    for m in result.values():
        assert m.status == Status.UNKNOWN and m.value is None
        assert m.issues[0].wall == "street"


def test_floor_missing_only_affects_row_metrics():
    result = measure(wall([window("b", 5, floor=None)]), wall([], "back"))
    assert result.pop("window_wall_share").value == 0.5
    assert result.pop("window_concentration").value == 0.5
    for m in result.values():
        assert m.status == Status.UNKNOWN and m.issues[0].elements == ("b",)


def test_one_lower_axis_cannot_match_two_upper_windows():
    windows = [window("a", 20), window("b", 19, 2), window("c", 21, 2)]
    assert measure(wall(windows))["axis_repeat_share"].value == pytest.approx(2 / 3)
    assert measure(wall([window("a", 20), window("b", 21.01, 2)]))["axis_repeat_share"].value == 0


def test_pairs_do_not_cross_floors_or_walls():
    front = wall([window("a", 10), window("b", 90, 3)])
    back = wall([window("c", 90, 2)], "back")
    result = measure(front, back)
    assert result["axis_repeat_share"].status == Status.NOT_APPLICABLE
    assert result["axis_mirror_share"].value == 0


def test_mirror_is_one_to_one_including_center():
    windows = [window("a", 10), window("b", 50), window("c", 89), window("d", 91)]
    assert measure(wall(windows))["axis_mirror_share"].value == 0.75


def test_weighted_rows_and_scale_invariance():
    def example(scale):
        street = wall(
            [
                window(str(i), x * scale, floor, width=2 * scale)
                for i, (x, floor) in enumerate([(10, 1), (90, 1), (10, 2), (25, 3)])
            ],
            width=100 * scale,
        )
        return measure(street, wall([], "back", 40 * scale))

    baseline = example(1)
    assert baseline["axis_repeat_share"].value == pytest.approx(2 / 5)
    assert baseline["axis_mirror_share"].value == 0.5
    for key, result in example(0.003).items():
        assert result.value == pytest.approx(baseline[key].value)


def test_row_gaps_include_edges_and_merge_overlapping_projections():
    windows = [window("a", 40, width=40), window("b", 45, width=5), window("c", 95, width=10)]
    result = measure(wall(windows))
    assert result["max_row_gap_share"].value == pytest.approx(0.30)
    assert result == measure(wall(windows[::-1]))
    windows.append(window("d", 10, floor=2, width=10))
    assert measure(wall(windows))["max_row_gap_share"].value == pytest.approx(0.85)

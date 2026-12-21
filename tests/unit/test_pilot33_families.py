"""data: Разделение и повтор пилота — единица разбиения целый дом."""

import pytest

from genfacade.datasets.synthetic import build
from genfacade.schema import Split
from tools.hybrid.fresh.pilot33 import families

RECT = [(0, 0), (0, 5), (8, 5), (8, 0)]
CORNER = [(0, 0), (0, 7), (4, 7), (4, 4), (12, 4), (12, 0)]
COURT = [(0, 0), (0, 6), (2, 6), (2, 2), (6, 2), (6, 6), (8, 6), (8, 0)]
STEM = [(0, 0), (0, 4), (2, 4), (2, 6), (5, 6), (5, 4), (8, 4), (8, 0)]


@pytest.fixture(scope="module")
def house(cfg):
    return build.sample(33000, cfg)


def _with_outline(house, ring):
    plan = house.plan.model_copy(update={"outline": ring})
    return house.model_copy(update={"plan": plan})


def test_keys_ignore_openings_and_match_shape_key_32(house):
    clear = house.plan.model_copy(update={"openings": [], "walls": [], "sides": []})
    other = house.model_copy(update={"id": "variant", "plan": clear})
    assert families.keys(other) == families.keys(house)
    # wave32.shapeKey и pool32.hash для несимметричной Г и для 0,625 на границе округления.
    key = families.keys(_with_outline(house, CORNER))
    assert key["shape"] == "2700e101872631f200b1fcb720adec9245bceff0c09de4e38673ac95efa9eac9"
    key = families.keys(_with_outline(house, RECT))
    assert key["coarse"] == "7f6934ab46e55c8028819f8ea68cb3e212e28fa11f5bd0525d64d70d379a57d6"


@pytest.mark.parametrize(("ring", "form"), [
    (RECT, "rectangle"), (CORNER, "l"), (COURT, "u"), (STEM, "projection"),
])
def test_family_survives_translation_dihedral_group_and_traversal(house, ring, form):
    keys = families.keys(_with_outline(house, ring))
    for _ in range(4):
        ring = [(5 - y, x + 7) for x, y in ring[1:] + ring[:1]]
        mirror = [(-x, y) for x, y in ring]
        for points in [ring, ring[::-1], mirror, mirror[::-1]]:
            case = _with_outline(house, points)
            assert families.keys(case) == keys
            assert families.form(case).value == form


def test_scale_is_uniform_and_coarse_overlap_is_only_a_diagnostic(house):
    def stretch(sx, sy):
        return families.keys(_with_outline(house, [(x * sx, y * sy) for x, y in RECT]))

    small, large, distorted = stretch(1, 1), stretch(1.7, 1.7), stretch(1, 1.01)
    assert small["shape"] == large["shape"] != distorted["shape"]
    assert small["plan"] != large["plan"]
    assert small["coarse"] == large["coarse"] == distorted["coarse"]
    assert families.split(small["shape"]) is families.split(large["shape"])


def test_refuse_missing_plan_and_degenerate_contour(house):
    with pytest.raises(ValueError):
        families.keys(house.model_copy(update={"plan": None}))
    with pytest.raises(ValueError):
        families.keys(_with_outline(house, [(1, 0), (1, 2), (1, 3)]))


def test_report_distinguishes_shared_keys_from_houses():
    def row(n, part, original):
        return dict(shape=f"{n:064x}", plan=str(n), coarse="both", form="rectangle",
                    split=part.value, original_split=original.value)

    val, train = Split.VAL, Split.TRAIN
    rows = [row(5, val, val), row(5, val, val), row(5, val, train), row(6, train, train)]
    result = families.report(rows)
    assert result == families.report(rows[::-1])
    assert result["changed"] == 1
    assert result["wrong_split"] == 0
    assert result["current"]["counts"] == {"train": 1, "val": 3, "test": 0}
    assert result["current"]["forms"]["val"]["l"] == 0
    assert result["current"]["max_form_gap"] == 0
    assert result["current"]["keys"]["shape"] == {
        "distinct": 2, "repeated": 1, "max_group": 3, "train": 1, "val": 1,
        "shared": 0, "val_seen": 0}
    assert result["original"]["keys"]["plan"]["shared"] == 1
    assert result["original"]["keys"]["shape"]["val_seen"] == 2
    assert result["current"]["keys"]["coarse"]["val_seen"] == 3
    assert families.report([row(5, Split.TEST, val)])["wrong_split"] == 1
    assert families.report([])["current"]["max_form_gap"] is None

"""Два этажа, обратный обход стен, разные маски выхода и разметка 3.6."""

import pytest

from genfacade import config
from genfacade.schema import EPS, Mode, Side
from tools.hybrid.fresh import bridge32, bundle32_sides
from tools.hybrid.fresh.corpus36 import labels
from tools.hybrid.fresh.pilot33.check import Reject


@pytest.fixture
def example():
    points = [[0, 0], [10, 0], [10, 8], [0, 8]]
    levels = [dict(floor=floor, pts=points) for floor in (1, 2)]
    openings = [
        [dict(u=5, width=0.9, b=0, t=2.2, kind="entry", panes=1)],
        [dict(u=2, width=1.2, b=b, t=b + 1.4, kind="window", panes=2) for b in (0.8, 3.8)],
        [dict(u=4, width=1.2, b=0, t=2.2, kind="exit", panes=1)],
        [],
    ]
    walls, details = [], []
    for i, row in enumerate(openings):
        t = 8 if i % 2 else 10
        walls.append(
            dict(
                index=i,
                start=points[i],
                end=points[(i + 1) % 4],
                length=t,
                top=[[0, 6], [t, 6]],
                openings=row,
            )
        )
        details.append(
            dict(items=[dict(cells=[dict(x=x, y=0) for x in range(o["panes"])]) for o in row])
        )
    zone = dict(
        role="accent",
        material="slats",
        color="#765432",
        wall=0,
        points=[[4.01, 0], [5.99, 0], [5.99, 3], [4.01, 3]],
    )
    house = dict(
        c=dict(material="brick", floors=2, roof="flat", level=3, base=0.45, grade=0),
        eaves=6,
        planes=[[0, 0, 6]],
        storeys=levels,
        walls=walls,
        colors=dict(main="#aabbcc", plinth="#123456", accent="#765432"),
        metrics=dict(details=details, finishes=dict(zones=[zone])),
    )
    sides = [Side.model_validate(s) for s in bundle32_sides.annotations(house)[0]["sides"]]
    draft = bridge32.draft(sides, 0.18)
    return house, {mode: bridge32.metric_plan(draft, sides, mode) for mode in Mode}


def test_readback_both_masks(example):
    sample, stats = labels.make(*example, "h01", config.load())
    assert stats["openings"] == 4 and stats["windows"] == 2
    assert stats["accent_m"] == pytest.approx(0.01)
    assert stats["modes"][Mode.BLIND]["given"] == 1
    assert stats["modes"][Mode.WITH_OPENINGS]["given"] == 3
    for mode in Mode:
        result = stats["modes"][mode]
        assert max(result["opening_m"], result["zone_m"]) < EPS
        assert set(result["hashes"]) == {"h01"}
    lower, upper = sample.sheet.facades[3].elements
    assert lower.fixed and not upper.fixed
    assert upper.floor == 2 and upper.variant.cols == 2 and upper.variant.rows == 1
    assert sample.sheet.facades[0].zones[-1].material == "accent"
    assert sample.sheet.spec.materials[-1].kind == "wood"


def test_reject_loss_of_door(example):
    house, parsed = example
    parsed[Mode.WITH_OPENINGS].sides[2].openings.clear()
    with pytest.raises(Reject):
        labels.make(house, parsed, "h01", config.load())


def test_reject_axis_overwrite(example):
    house, parsed = example
    house["walls"][1]["openings"][1]["u"] += 0.1
    with pytest.raises(Reject):
        labels.make(house, parsed, "h01", config.load())


def test_reject_loss_of_upper_window_even_with_matching_detail_count(example):
    house, parsed = example
    house["c"]["fixed"] = [wall["openings"].copy() for wall in house["walls"]]
    house["walls"][1]["openings"].pop()
    house["metrics"]["details"][1]["items"].pop()
    with pytest.raises(Reject, match="studio_fixed"):
        labels.make(house, parsed, "h01", config.load())


def test_gable_accent_only_below_eaves_and_roof_is_measured(example):
    house, parsed = example
    house["c"]["roof"] = "gable"
    house["planes"] = [[0.5, 0, 6], [-0.5, 0, 11]]
    for i in (0, 2):
        house["walls"][i]["top"] = [[0, 6], [5, 8.5], [10, 6]]
    zone = house["metrics"]["finishes"]["zones"][0]
    zone["points"] = [[4, 0], [6, 0], [6, 8], [5, 8.5], [4, 8]]
    sheet, _, stats = labels._project(house, parsed, config.load())
    assert stats["accent_above_m2"] == pytest.approx(4.5)
    assert max(y for _, y in sheet.facades[0].zones[-1].shape) == sheet.spec.eaves_m
    assert labels._roof_error(house, sheet) <= EPS
    house["walls"][2]["top"][1][1] -= 0.3
    assert labels._roof_error(house, sheet) == pytest.approx(0.3)


def test_metal_cassettes_keep_source_and_project_both_masks(example):
    house, parsed = example
    house["c"]["material"] = "cassette"
    sample, stats = labels.make(house, parsed, "h04", config.load())
    assert house["c"]["material"] == "cassette"
    assert sample.sheet.spec.materials[0].kind == "metal"
    assert set(stats["modes"]) == set(Mode)
    house["c"]["material"] = "unlisted"
    with pytest.raises(Reject, match="material"):
        labels.make(house, parsed, "h04", config.load())

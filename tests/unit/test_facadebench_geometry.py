"""evaluation, Метрики одной командой — геометрия, связи деталей и входа."""

import pytest

from facadebench.core import Context, Element, House, Status, Task, Wall
from facadebench.geometry import CHECKS


def element(name, kind, box, parent=None):
    x, y, width, height = box
    return Element(id=name, type=kind, x=x, y=y, width=width, height=height, parent=parent)


WINDOW = element("w", "window", (1, 1, 1, 1))
NEIGHBOR = element("n", "window", (3, 1, 1, 1))
DOOR = element("d", "door", (5, 0.3, 1, 2))
CANOPY = element("c", "canopy", (4.8, 2.4, 1.4, 0.2), "d")
PORCH = element("p", "porch", (4.5, 0, 2, 0.3))
FRAME = element("f", "molding", (0.9, 1, 1.2, 1.1), "w")
SILL = element("s", "sill", (0.9, 0.9, 1.2, 0.1), "w")
SHUTTER = element("b", "blind", (2.1, 1, 0.4, 1), "w")


def report(elements, **kwargs):
    wall = Wall(id="front", width=8, height=4, elements=elements, **kwargs)
    context = Context(House(walls=[wall]), Task())
    return {check.id: check.compute(context) for check in CHECKS}


def test_unknown_not_empty():
    for result in report(None).values():
        assert result.status == Status.UNKNOWN and result.issues
    for result in report([]).values():
        assert result.status == Status.NOT_APPLICABLE
    assert report([WINDOW], known=["window"])["detail_fit"].status == Status.UNKNOWN


def test_wall_covers_whole_opening():
    # Ниша сверху пересекает окно, хотя все четыре угла окна лежат в стене.
    outline = [(0, 0), (8, 0), (8, 4), (1.7, 4), (1.7, 1.5), (1.3, 1.5), (1.3, 4), (0, 4)]
    result = report([WINDOW], outline=outline)["wall_bounds"]
    assert result.status == Status.FAIL and result.value == 1
    assert result.issues[0].wall == "front" and result.issues[0].elements == ("w",)
    assert report([DOOR], outline=outline)["wall_bounds"].status == Status.PASS
    assert report([WINDOW.model_copy(update={"x": -0.01})])["wall_bounds"].status == Status.FAIL


def test_openings_touch_and_overlap():
    garage = element("g", "garage_door", (2, 0, 3, 2))
    clean = report([WINDOW, garage, DOOR])["opening_overlap"]
    assert clean.status == Status.PASS and clean.value == 0
    bad = report([WINDOW, garage.model_copy(update={"width": 3.1}), DOOR])["opening_overlap"]
    assert bad.status == Status.FAIL and bad.value == 1
    assert set(bad.issues[0].elements) == {"g", "d"}


def test_own_family_and_foreign_overlap():
    items = [WINDOW, NEIGHBOR, FRAME, SILL]
    clean = report([*items, SHUTTER])
    for key in ("detail_fit", "detail_overlap", "detail_bounds"):
        assert clean[key].status == Status.PASS
    shifted = report([*items, SHUTTER.model_copy(update={"x": 3})])
    overlap = shifted["detail_overlap"]
    assert overlap.status == Status.FAIL and overlap.value == 1
    assert set(overlap.issues[0].elements) == {"b", "n"}
    assert set(shifted["detail_fit"].issues[0].elements) == {"b", "w"}
    assert report([WINDOW, SILL.model_copy(update={"x": -1})])[
        "detail_bounds"].status == Status.FAIL


@pytest.mark.parametrize(("part", "change"), [
    (FRAME, {"width": 1}),
    (SILL, {"y": 2}),
    (SHUTTER, {"height": 0.25}),
    (SHUTTER, {"parent": "absent"}),
    (SHUTTER, {"parent": "d"}),
])
def test_bad_attachment(part, change):
    result = report([WINDOW, DOOR, part.model_copy(update=change)])["detail_fit"]
    assert result.status == Status.FAIL and part.id in result.issues[0].elements


def test_matching_without_explicit_parent():
    frame = FRAME.model_copy(update={"parent": None})
    checks = report([WINDOW, frame])
    assert checks["detail_fit"].status == checks["detail_overlap"].status == Status.PASS
    assert report([frame], known=["molding"])["detail_fit"].status == Status.UNKNOWN
    assert report([frame])["detail_fit"].status == Status.FAIL


def test_entrance():
    assert report([DOOR, CANOPY, PORCH])["entry_fit"].status == Status.PASS
    bad = [DOOR, CANOPY.model_copy(update={"y": 2}), PORCH.model_copy(update={"x": 1})]
    result = report(bad)["entry_fit"]
    assert result.status == Status.FAIL and result.value == 2
    pillar = element("pole", "pillar", (5.4, 0, 0.3, 3))
    blocked = report([DOOR, pillar])["entry_obstacles"]
    assert blocked.status == Status.FAIL and set(blocked.issues[0].elements) == {"d", "pole"}
    assert report([DOOR])["entry_obstacles"].status == Status.PASS


def test_shutter_crosses_own_molding():
    offset = SHUTTER.model_copy(update={"x": 2})
    result = report([WINDOW, FRAME, offset])["detail_overlap"]
    assert result.status == Status.FAIL and set(result.issues[0].elements) == {"f", "b"}


def test_missing_side_does_not_hide_measured_conflict():
    first = Wall(id="front", width=8, height=4, elements=[WINDOW, NEIGHBOR])
    other = first.model_copy(update={"id": "side", "elements": [WINDOW, SHUTTER]})
    last = first.model_copy(update={"id": "back", "elements": None})
    check = next(c for c in CHECKS if c.id == "opening_overlap")
    clean = Context(House(walls=[first, other]), Task())
    assert check.compute(clean).status == Status.PASS
    assert check.compute(Context(House(walls=[first, last]), Task())).status == Status.UNKNOWN
    clash = NEIGHBOR.model_copy(update={"x": 1.5})
    bad = first.model_copy(update={"elements": [WINDOW, clash]})
    result = check.compute(Context(House(walls=[bad, last]), Task()))
    assert result.status == Status.FAIL and result.value == 1
    assert [issue.wall for issue in result.issues] == ["front", "back"]


def test_wrong_category_of_explicit_parent_with_partial_data():
    checks = report([DOOR, SHUTTER.model_copy(update={"parent": "d"})], known=["door"])
    assert checks["detail_fit"].status == Status.FAIL


def test_slope_bounds():
    from facadebench import evaluate

    window = dict(id="w", cls="window", x_m=1, y_m=4, w_m=2, h_m=2, variant={"kind": "slope"})
    normals = [(1, 0), (0, 1), (-1, 0), (0, -1)]
    faces = [dict(side=dict(index=i, length_m=8, orientation=n), elements=[])
             for i, n in enumerate(normals)]
    face = faces[1]
    face["elements"] = [window]
    sheet = dict(spec=dict(eaves_m=4, roof=dict(kind="gable", pitch_deg=45)), facades=faces)
    assert evaluate(sheet, profile="0.2.0").checks["wall_bounds"].status == Status.FAIL
    result = evaluate(sheet)
    assert len(result.checks) == 47
    assert result.checks["wall_bounds"].status == Status.PASS
    for change in (dict(variant=None), dict(y_m=7), dict(y_m=5.5), dict(x_m=-0.1)):
        face["elements"] = [window | change]
        assert evaluate(sheet).checks["wall_bounds"].status == Status.FAIL


def test_slope_contour_and_clearance():
    from shapely import Polygon, box

    from facadebench.geometry import _slope_shape

    wall = Polygon([(0, 0), (8, 0), (8, 4), (4, 8), (0, 4)])
    clear = box(2, 4, 4, 5)
    assert _slope_shape(clear, wall, 4).equals(clear)
    peak = _slope_shape(box(2, 4, 6, 7), wall, 4)
    expected = Polygon([(2, 4), (6, 4), (6, 5), (4, 7), (2, 5)])
    assert peak.symmetric_difference(expected).area < 1e-8


def test_slope_tag_without_outline_is_rejected():
    from facadebench import evaluate

    gable = [(0, 0), (8, 0), (8, 4), (4, 8), (0, 4)]
    protruding = dict(id="w", type="window", x=1, y=4, width=2, height=2, variant="slope")
    wall = dict(id="front", width=8, height=4, outline=gable, elements=[protruding])

    no_outline = evaluate(wall)
    assert no_outline.to_dict()["checks"]["wall_bounds"]["version"] == "2"
    assert no_outline.checks["wall_bounds"].status == Status.FAIL

    unclipped = dict(protruding, outline=[(1, 4), (3, 4), (3, 6), (1, 6)])
    assert evaluate(dict(wall, elements=[unclipped])).checks["wall_bounds"].status == Status.FAIL

    clipped = dict(protruding, outline=[(1, 4), (3, 4), (3, 6), (2.28, 6), (1, 4.72)])
    assert evaluate(dict(wall, elements=[clipped])).checks["wall_bounds"].status == Status.PASS
    assert evaluate(dict(wall, elements=[clipped]), profile="0.2.0").checks[
        "wall_bounds"
    ].status == Status.FAIL

    bowtie = dict(protruding, outline=[(1, 4), (3, 6), (3, 4), (1, 6)])
    assert evaluate(dict(wall, elements=[bowtie])).checks["wall_bounds"].status == Status.FAIL


def test_profile_composition_16_hard_6_soft_25_info():
    from facadebench import evaluate

    wall = Wall(
        id="front",
        width=8,
        height=4,
        elements=[
            WINDOW.model_copy(update={"floor": 1}),
            DOOR.model_copy(update={"floor": 1}),
            CANOPY.model_copy(update={"y": 2.0}),  # soft entry_fit FAIL
        ],
    )
    house = House(walls=[wall], floors=1, roof="gable", pitch=30)
    task = Task(min_windows=1, window_floors=[1], floor_edges=[0.0, 4.0])
    rep = evaluate(house, task=task, profile="0.2.1")
    assert len(rep.definitions) == 47
    hard_ids = {c.id for c in rep.definitions if c.hard}
    soft_ids = {
        "detail_bounds",
        "detail_overlap",
        "detail_fit",
        "entry_fit",
        "entry_obstacles",
        "roof_pitch",
    }
    info_ids = {c.id for c in rep.definitions if c.id not in hard_ids and c.id not in soft_ids}
    assert len(hard_ids) == 16
    assert len(soft_ids) == 6
    assert len(info_ids) == 25
    assert rep.checks["entry_fit"].status == Status.FAIL
    assert rep.status == Status.PASS

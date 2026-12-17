"""Метрики одной командой. Описательные признаки отделки и деталей."""

import pytest

from facadebench.appearance import CHECKS
from facadebench.core import Context, Element, House, Status, Task, Wall, Zone


def _element(kind, name, x, **attrs):
    return Element(**(dict(type=kind, id=name, x=x, y=1, width=1, height=1) | attrs))


def _wall(*elements, **attrs):
    return Wall(**(dict(id="a", width=8, height=4, elements=list(elements)) | attrs))


def _measure(*walls, **options):
    context = Context(House(walls=walls, **options), Task())
    assert all(not check.hard for check in CHECKS)
    return {check.id: check.compute(context) for check in CHECKS}


def _window():
    return _element("window", "w", 2)


def _sill(**attrs):
    return _element("sill", "s", 2, **(dict(y=0.9, height=0.1) | attrs))


def test_sill_counts_openings_once_and_is_invariant_to_order():
    items = [_window(), _element("window", "w2", 5), _sill(), _sill(id="s2", parent="w")]
    blank = _wall(id="blank", known=["window"])
    for walls in [(_wall(*items), blank), (blank, _wall(*reversed(items)))]:
        result = _measure(*walls)["sill_coverage"]
        assert result.status == Status.INFO and result.value == 0.5
    assert (
        _measure(_wall(*items), _wall(id="other", elements=None))["sill_coverage"].status
        == Status.UNKNOWN
    )


def test_known_absence_unknown_and_no_denominator_are_distinct():
    for name in ("sill_coverage", "shutter_pair_coverage", "molding_coverage"):
        outcome = _measure(_wall(_window()))[name]
        assert outcome.status == Status.INFO and outcome.value == 0
        unknown = _measure(_wall(_window(), known=["window"]))[name]
        assert unknown.status == Status.UNKNOWN and unknown.issues and unknown.value is None
        assert _measure(_wall())[name].status == Status.NOT_APPLICABLE


def test_ambiguous_geometry_needs_parent_and_an_explicit_parent_needs_geometry():
    windows = [_window(), _element("window", "w2", 4)]
    result = _measure(_wall(*windows, _sill(width=3)))["sill_coverage"]
    assert result.status == Status.UNKNOWN and result.issues[0].wall == "a"
    assert "s" in result.issues[0].elements
    for part, expected in [
        (_sill(width=3, parent="w"), 0.5),
        (_sill(parent="w2"), 0),
        (_sill(parent="missing"), 0),
        (_sill(y=0), 0),
    ]:
        assert _measure(_wall(*windows, part))["sill_coverage"].value == expected


def test_shutters_on_opposite_sides_and_full_molding():
    left = _element("blind", "l", 1.5, width=0.5)
    right = _element("blind", "r", 3, width=0.5)
    trim = _element("molding", "m", 2)
    result = _measure(_wall(_window(), left, right, trim))
    assert result["shutter_pair_coverage"].value == 1
    assert result["molding_coverage"].value == 1
    result = _measure(
        _wall(
            _window(),
            left,
            left.model_copy(update={"id": "l2"}),
            trim.model_copy(update={"height": 0.2}),
        )
    )
    assert result["shutter_pair_coverage"].value == 0
    assert result["molding_coverage"].value == 0


def test_canopy_uses_pedestrian_doors_only_and_local_ids():
    door = _element("door", "d", 1)
    garage = _element("garage_door", "g", 5)
    canopy = _element("canopy", "c", 1, y=2, height=0.2, parent="d")
    a = _wall(door, garage, canopy)
    b = _wall(door, id="b")
    assert _measure(a, b)["canopy_coverage"].value == 0.5
    assert _measure(_wall(garage))["canopy_coverage"].status == Status.NOT_APPLICABLE
    bad = canopy.model_copy(update={"y": 1})
    assert _measure(_wall(door, bad))["canopy_coverage"].value == 0


def _zone(role, x1, **attrs):
    return Zone(role=role, material="wood", polygon=[(0, 0), (x1, 0), (x1, 4), (0, 4)], **attrs)


def test_accents_clipped_to_wall_weighted_by_area_and_painted_in_order():
    zones = [_zone("main", 8), _zone("accent", 6), _zone("accent", 4), _zone("band", 2)]
    a = _wall(zones=zones)
    b = _wall(id="b", width=4, zones=[])
    assert _measure(a, b)["accent_area_share"].value == pytest.approx(4 / 12)
    covered = _wall(zones=list(reversed(zones)))
    assert _measure(covered)["accent_area_share"].value == 0
    triangle = _wall(zones=[_zone("accent", 4)], outline=[(0, 0), (8, 0), (0, 4)])
    assert _measure(triangle)["accent_area_share"].value == pytest.approx(0.75)


def test_accent_area_cannot_be_inferred_from_incomplete_or_invalid_shapes():
    invalid = _zone("accent", 4).model_copy(update={"polygon": [(0, 0), (4, 4), (0, 4), (4, 0)]})
    for wall in (_wall(), _wall(outline_complete=False, zones=[]), _wall(zones=[invalid])):
        result = _measure(wall)["accent_area_share"]
        assert result.status == Status.UNKNOWN and result.value is None
        assert result.issues[0].wall == wall.id


def test_door_pairs_and_contrast_use_only_same_wall_colors():
    door = _element("door", "d", 1, variant="panel", color="#FFFFFF")
    other = _element("door", "e", 4, variant="glass", color="#FFFFFF")
    a = _wall(door, other, zones=[_zone("main", 8, color="#000000")])
    b = _wall(
        door.model_copy(update={"color": "#000000"}),
        id="b",
        zones=[_zone("main", 8, color="#FFFFFF")],
    )
    result = _measure(a, b)
    assert result["door_variant_agreement"].value == pytest.approx(1 / 3)
    assert result["door_wall_contrast"].value == pytest.approx(21)
    assert _measure(b)["door_variant_agreement"].status == Status.NOT_APPLICABLE
    missing = _wall(_element("door", "x", 4), door)
    for name in ("door_variant_agreement", "door_wall_contrast"):
        assert _measure(missing)[name].status == Status.UNKNOWN
    fallback = _measure(_wall(door), palette={"main": "#ffffff"})
    assert fallback["door_wall_contrast"].value == 1


def test_door_contrast_uses_minimum_and_requires_all_door_colors():
    a = _element("door", "a", 1, color="#000000")
    b = _element("door", "b", 4, color="#FFFFFF")
    options = dict(palette={"main": "#000000"})
    assert _measure(_wall(a, b), **options)["door_wall_contrast"].value == 1
    incomplete = _wall(a, b.model_copy(update={"color": None}))
    missing = _measure(incomplete, **options)["door_wall_contrast"]
    assert missing.status == Status.UNKNOWN and "b" in missing.issues[0].elements
    absent = _measure(_wall(a, b), _wall(elements=None, id="b"), **options)
    for name in ("canopy_coverage", "door_variant_agreement", "door_wall_contrast"):
        assert absent[name].status == Status.UNKNOWN

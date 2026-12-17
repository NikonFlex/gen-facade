"""Проверки, независимые от генератора и его словарей."""

import pytest

from facadebench.contextual import CHECKS
from facadebench.core import Context, House, Status, Task, Wall, Zone


def _zone(x0=0, x1=4, material="wood", **kwargs):
    return Zone(role="main", material=material,
                polygon=[(x0, 0), (x1, 0), (x1, 2), (x0, 2)], **kwargs)


def _wall(name="first", **kwargs):
    return Wall(id=name, width=4, height=2, **kwargs)


def _run(*walls, requested=None, **kwargs):
    context = Context(House(walls=list(walls) or [_wall()], **kwargs), Task(style=requested))
    return {check.id: check.compute(context) for check in CHECKS}


def test_only_requested_style_can_select_reference_group():
    house = dict(style="classic", roof="flat", pitch=0)
    assert _run(**house)["style_roof_frequency"].status == Status.UNKNOWN
    result = _run(requested="modern", **house)
    metric = result["style_roof_frequency"]
    assert metric.status == Status.INFO and metric.value == pytest.approx(108 / 212)
    assert result["roof_pitch"].value == 0
    rare = _run(requested="chalet", roof="shed")["style_roof_frequency"]
    assert rare.status == Status.INFO and rare.value == 0
    for style, roof in (("other", "shed"), ("classic", "custom")):
        metric = _run(requested=style, roof=roof)["style_roof_frequency"]
        assert metric.status == Status.UNKNOWN and metric.value is None


def test_paint_contrast_and_distinct_colors_include_actual_zones():
    result = _run(_wall(zones=[_zone(color="#FFFFFF")]), roof_color="#000000",
                  palette={"accent": "#ffffff", "main": "#ffffff"})
    assert result["color_count"].value == 2
    assert result["roof_wall_contrast"].value == pytest.approx(21)
    assert _run(roof_color="#ff0000")["roof_wall_contrast"].status == Status.UNKNOWN
    dark = _run(palette={"main": "#777777", "roof": "#000000"})
    assert dark["roof_wall_contrast"].value == pytest.approx(4.6895, abs=1e-4)


def test_zone_union_respects_overlap_and_outline():
    result = _run(_wall(zones=[_zone(0, 2), _zone(1, 3)]))
    assert result["zone_coverage"].value == pytest.approx(0.75)
    assert result["zone_geometry"].status == Status.PASS
    result = _run(_wall(outline=[(0, 0), (4, 0), (0, 2)], zones=[_zone()]))
    assert result["zone_coverage"].value == 1
    assert result["zone_geometry"].status == Status.FAIL
    assert result["zone_geometry"].issues[0].wall == "first"


def test_invalid_or_missing_zone_geometry_cannot_give_full_coverage():
    invalid = _zone().model_copy(update={"polygon": [(0, 0), (4, 2), (0, 2), (4, 0)]})
    result = _run(_wall(zones=[invalid]))
    assert result["zone_geometry"].status == Status.FAIL
    assert result["zone_coverage"].status == Status.UNKNOWN
    assert _run(_wall(zones=[]))["zone_coverage"].value == 0
    partial = _run(_wall(zones=[_zone()]), _wall("second"))
    for name in ("zone_coverage", "zone_geometry"):
        assert partial[name].status == Status.UNKNOWN and partial[name].issues


def test_only_compare_observed_edges_in_known_cycle():
    walls = [_wall(zones=[_zone(0, 1, "brick"), _zone(1, 4)]),
             _wall("second", zones=[_zone(material="brick")]), _wall("third", zones=[_zone()])]
    assert _run(*walls)["corner_material_change"].status == Status.UNKNOWN
    result = _run(*walls, closed=True)["corner_material_change"]
    assert result.status == Status.INFO
    assert result.value == pytest.approx(1 / 3)
    assert result.issues[0].wall == "second" and "third" in result.issues[0].message


def test_joint_frequency_uses_known_material_and_excludes_unclassified_cards():
    kwargs = dict(requested="barnhouse", roof="gable")
    name = "style_wall_roof_frequency"
    assert _run(_wall(zones=[_zone()]), **kwargs)[name].value == pytest.approx(234 / 426)
    assert _run(_wall(zones=[_zone(material="custom")]), **kwargs)[name].status == Status.UNKNOWN
    assert _run(**kwargs)["style_roof_frequency"].value == pytest.approx(422 / 428)
    assert _run(**kwargs)[name].status == Status.UNKNOWN


def test_unrequested_unannotated_zones_do_not_block_other_checks():
    result = _run()
    assert result["zone_geometry"].status == Status.NOT_APPLICABLE
    assert result["zone_coverage"].status == Status.UNKNOWN
    assert result["color_count"].status == Status.UNKNOWN
    assert _run(pitch=95)["roof_pitch"].status == Status.FAIL


def test_corner_changes_measured_on_visible_lengths():
    overlay = Zone(role="plinth", material="stone", polygon=[(0, 0), (4, 0), (4, 1), (0, 1)])
    result = _run(_wall(zones=[_zone(), overlay]), _wall("second", zones=[_zone()]),
                  _wall("third", zones=[_zone()]), closed=True)
    assert result["corner_material_change"].value == pytest.approx(1 / 3)

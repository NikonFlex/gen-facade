"""Public inputs, annotated SVG and the optional conversion from a GenFacade record."""

import json

import pytest

from facadebench.adapters import load, task_from_sheet
from facadebench.core import Opening


def test_single_relative_facade_preserves_explicit_ids_and_assigns_missing(tmp_path):
    rect = dict(type="window", x=1, y=2, width=3, height=2)
    raw = dict(unit="relative", width=10, height=6, elements=[rect, dict(rect, id="e0")])
    path = tmp_path / "wall.json"
    path.write_text(json.dumps(raw), encoding="utf-8-sig")
    house = load(path)
    assert load(house) == load(str(path)) == load(raw) == house
    assert "id" not in rect and house.unit == "relative"
    assert house.walls[0].id == "0"
    assert [element.id for element in house.walls[0].elements] == ["e1", "e0"]


def test_neutral_house_with_partial_data():
    raw = dict(width=10, height=6)
    walls = load({"id": "test", "walls": [raw, dict(raw, elements=[])]}).walls
    assert [w.id for w in walls] == ["0", "1"]
    assert not walls[0].observes("door")
    assert walls[1].observes("door")
    with pytest.raises(ValueError):
        load({"walls": [raw, {"invalid": 2}]})


def test_svg_local_coordinates_and_unreported_classes(tmp_path):
    path = tmp_path / "wall.svg"
    path.write_text("""
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 20 80 50" data-known="window">
        <rect data-type="window" x="5" y="23" width="12" height="15" id="a"
              data-floor="1" fill="#534ABC"/>
        <rect data-type="sill" data-parent="a" x="5" y="38" width="12" height="1"/>
    </svg>""")
    house = load(path)
    wall = house.walls[0]
    window, sill = wall.elements
    assert (house.unit, wall.width, wall.height) == ("relative", 80, 50)
    assert (window.x, window.y, window.color, window.floor) == (15, 32, "#534ABC", 1)
    assert sill.parent == window.id == "a"
    assert wall.observes("window") and not wall.observes("door")


@pytest.mark.parametrize("body", [
    "<!DOCTYPE svg><svg viewBox='0 0 2 2'/>",
    "<svg viewBox='0 0 2 2'><script/></svg>",
    "<svg viewBox='0 0 2 2'><rect width='1' height='1'/></svg>",
    "<svg viewBox='0 0 2 2'><rect transform='translate(0 1)' "
    "data-type='window' width='1' height='1'/></svg>",
    "<svg viewBox='0 0 2 2'><g/></svg>",
    "<svg viewBox='0 0 2 2'>",
])
def test_svg_rejects_unsafe_and_unsupported_content(body, tmp_path):
    path = tmp_path / "wall.svg"
    path.write_text(body)
    with pytest.raises(ValueError):
        load(path)


@pytest.fixture
def sheet():
    spec = dict(floors=2, plinth_m=0.25, eaves_m=3, style="modern", wall_decor="bands",
                roof=dict(kind="gable", material="r", pitch_deg=45),
                materials=[dict(id="r", kind="tile", color="#882233")])
    window = dict(id="w", cls="window", floor=2, x_m=1, y_m=3, w_m=1, h_m=0.9,
                  variant={"kind": "regular"})
    blind = dict(window, id="b", cls="blind", parent="w", material="r", variant=None)
    side = dict(index=7, length_m=4, has_entrance=True,
                openings=[dict(kind="entrance", x_m=2, width_m=0.8),
                          dict(kind="window", x_m=0.5, width_m=1.1)])
    zone = dict(role="main", shape=[[0, 0], [4, 0], [4, 3], [0, 3]], material="r")
    return dict(spec=spec, facades=[dict(side=side, elements=[window, blind], zones=[zone])],
                wall_gables=[dict(side=7, x0_m=0, x1_m=4, pitch_deg=45)])


def test_native_sample_and_sheet(sheet):
    house = load({"id": "sample", "sheet": sheet})
    wall = house.walls[0]
    assert wall == load(sheet).walls[0] and wall.id == "7"
    assert (house.id, house.style, house.decor) == ("sample", "modern", "bands")
    assert (house.roof_material, house.roof_color) == ("tile", "#882233")
    assert house.terrace is None
    assert wall.zones[0].material == "tile" and wall.zones[0].color == "#882233"
    assert wall.elements[0].variant == "regular"
    assert wall.elements[1].parent == "w" and wall.elements[1].color == "#882233"
    assert max(y for x, y in wall.outline) == pytest.approx(5)


def test_task_uses_only_visible_input(sheet):
    blind = task_from_sheet(sheet, mode="blind")
    assert blind.sides == ["7"]
    assert blind.openings == [Opening(wall="7", type="door", x=2, width=0.8)]
    visible = task_from_sheet({"sheet": sheet})
    assert visible.openings[1] == Opening(wall="7", type="window", x=0.5, width=1.1)
    sheet["facades"][0].pop("elements")
    assert task_from_sheet(sheet) == visible
    with pytest.raises(ValueError):
        task_from_sheet(sheet, mode="typo")


def test_wing_partial_gable_and_unknown_compound_contour(sheet):
    side = sheet["facades"][0]["side"]
    side.update(orientation=[0, 1], index=0)
    sheet["wall_gables"] = []
    sheet["wings"] = [dict(x0_m=-2, x1_m=4, y0_m=-8, y1_m=0)]
    sheet["roofs"] = [dict(kind="gable", pitch_deg=45, down_to="+x")]
    sheet["facades"][0]["runs"] = [dict(part=0, x0_m=0, x1_m=4, eaves_m=3)]
    wall = load(sheet).walls[0]
    assert (3, 6) in wall.outline
    assert not wall.outline_complete
    # Without the wing geometry, never infer an upper bound from this wall's eaves.
    sheet["wings"] = []
    assert not load(sheet).walls[0].outline_complete


def test_shed_pitch_follows_wall_direction(sheet):
    sheet["wall_gables"] = []
    sheet["spec"]["roof"].update(kind="shed", down_to="+y")
    normals = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    sheet["facades"] = [dict(side=dict(index=i, length_m=4, orientation=n))
                        for i, n in enumerate(normals)]
    house = load(sheet)
    assert house.closed
    assert (0, 7) in house.walls[1].outline and (4, 7) in house.walls[3].outline
    assert max(y for x, y in house.walls[2].outline) == pytest.approx(7)
    assert max(y for x, y in house.walls[0].outline) == pytest.approx(3)


def test_hipped_house_with_wings_but_no_runs_has_unknown_top(sheet):
    sheet["wall_gables"] = []
    sheet["spec"]["roof"].update(kind="hip")
    sheet["wings"] = [dict(x0_m=-2, x1_m=4, y0_m=-8, y1_m=0)]
    assert not load(sheet).walls[0].outline_complete


def test_untyped_plan_door_can_be_a_garage_but_not_entrance(sheet):
    from facadebench import Status, evaluate
    side = sheet["facades"][0]["side"]
    side["openings"] = [dict(kind="door", x_m=2, width_m=0.8)]
    raw = dict(id="7", width=4,height=3, elements=[
        dict(type="garage_door", x=2, y=0, width=0.8, height=2, floor=1)])
    def result():
        return evaluate(raw,task=task_from_sheet(sheet)).checks["task_openings"].status
    assert result() == Status.PASS
    side["openings"][0]["kind"] = "entrance"
    assert result() == Status.FAIL

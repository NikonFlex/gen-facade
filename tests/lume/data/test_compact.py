"""Компактный план должен пройти штатный путь до проекта."""

import pytest
from fastapi.testclient import TestClient

from lume import contracts, data, pipeline, studio


def _options(width=6, depth=5, levels=1):
    return data.RichHouseOptions(
        recipe=data.Recipe(full_storeys=levels),
        compact=data.CompactSize(width_m=width, depth_m=depth),
    )


def test_compact_project_and_repeat():
    from lume.pipeline.showcase import certify

    options = _options(5, 6)
    plan = data.synthesize_house_plan(7, contracts.make_rng(7), options)
    project = certify(7, options).project()
    assert project.rich_case.case.inputs.plan == plan == project.plan
    assert (plan.walls[0].end.x * 2, plan.walls[1].end.y) == (5, 6)
    assert contracts.DoorKind.GARAGE_GATE not in project.rich_case.door_kinds.values()
    assert not project.metrics.geometry.rule_messages
    assert pipeline.render_showcase_views(project)["mesh.glb"].startswith(b"glTF")


def test_compact_bounds():
    _options(16, 14)
    with pytest.raises(ValueError):
        _options(16, 14.1)
    for value in (4.9, 6.01, 16.1):
        with pytest.raises(ValueError):
            _options(value)
    with pytest.raises(ValueError):
        data.RichHouseOptions(
            recipe=data.Recipe(template=data.Template.L), compact=_options().compact
        )


def test_compact_rooms_and_windows():
    for levels in (1, 2):
        plan, _, graph, _, _ = data.house_layout(7, contracts.make_rng(7), _options(levels=levels))
        rooms = {r.role: r for r in graph.rooms}
        openings = {o.opening_id: o for o in plan.openings}
        bed = rooms[contracts.RoomRole.BEDROOM]
        assert bed.storey_index == levels
        assert openings["bedroom"].wall_id in bed.wall_ids
        pitch = plan.wings[0].eave_height_m / levels
        assert int(openings["bedroom"].sill_m / pitch) + 1 == levels
        assert openings["bathroom"].sill_m > openings["living"].sill_m
        assert openings["kitchen"].wall_id in rooms[contracts.RoomRole.KITCHEN].wall_ids
        assert len(graph.adjacencies) == len(graph.rooms) - 1


def test_compact_studio_gallery(tmp_path):
    client = TestClient(studio.create_live_app(tmp_path / "compact.db"))
    assert "/gallery?slots=501,502,503" in client.get("/studio").text
    page = client.get("/gallery?slots=501,502,503")
    assert page.status_code == 200 and page.text.count('class="mini3d"') == 3
    for slot in pipeline.compact_gallery_slots():
        assert client.get(f"/studio/mesh/{slot.slot_id}").content.startswith(b"glTF")
        assert "COMPLETED" in client.get(f"/studio?house={slot.slot_id}").text


def test_compact_room_program_changes_with_area():
    def layout(width):
        return data.house_layout(7, contracts.make_rng(7), _options(width, 6))

    small, _, simple, _, _ = layout(5)
    large, _, extended, _, _ = layout(12)
    assert len(extended.rooms) > len(simple.rooms)
    assert len(large.openings) > len(small.openings)
    assert any(r.role is contracts.RoomRole.UTILITY for r in extended.rooms)


def test_compact_mirror_changes_access():
    a, _, first, _, _ = data.house_layout(3, contracts.make_rng(3), _options())
    b, _, second, _, _ = data.house_layout(7, contracts.make_rng(7), _options())
    assert first.adjacencies != second.adjacencies
    assert a.openings != b.openings


def test_family_bedrooms_have_separate_aspects():
    slot = next(s for s in pipeline.compact_gallery_slots() if s.options.recipe.full_storeys == 2)
    plan, _, graph, _, _ = data.house_layout(slot.seed, contracts.make_rng(slot.seed), slot.options)
    bedrooms = [r for r in graph.rooms if r.role is contracts.RoomRole.BEDROOM]
    assert len(bedrooms) == 2 and all(r.storey_index == 2 for r in bedrooms)
    for side in (plan.walls[1], plan.walls[-1]):
        assert sum(side.wall_id in room.wall_ids for room in bedrooms) == 1
        assert any(o.wall_id == side.wall_id and o.sill_m > 3 for o in plan.openings)
    entry = next(o for o in plan.openings if o.is_main_entrance)
    windows = [o for o in plan.openings if 0 < o.sill_m < 3 and o.wall_id == entry.wall_id]
    assert any(o.offset_m + o.width_m < entry.offset_m for o in windows)
    assert any(o.offset_m > entry.offset_m + entry.width_m for o in windows)

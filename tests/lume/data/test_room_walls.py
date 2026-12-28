"""Спальни по верхним рядам и доступ из гостиной к выбранной террасе."""

import pytest

from lume import contracts, data, pipeline


def _layout(slot):
    return data.house_layout(slot.seed, contracts.make_rng(slot.seed), slot.options)


def test_second_floor_garden_bedroom():
    slot = pipeline.hundred_gallery_slots()[8]
    plan, _, graph, _, _ = _layout(slot)
    garden = plan.walls[2]
    assert sum(o.wall_id == garden.wall_id and o.sill_m > 3.5 for o in plan.openings) == 5
    bedrooms = [
        r
        for r in graph.rooms
        if r.role is contracts.RoomRole.BEDROOM and r.storey_index == 2 and not r.in_attic
    ]
    assert any(garden.wall_id in r.wall_ids for r in bedrooms)
    assert all(len(r.wall_ids) <= 2 for r in bedrooms)


@pytest.mark.parametrize("index", [501, 502, 503])
def test_terrace_reachable_from_living_room(index):
    slot = next(s for s in pipeline.compact_gallery_slots() if s.index == index)
    plan, _, graph, _, doors = _layout(slot)
    terrace = next(
        o
        for o in plan.openings
        if not o.is_main_entrance and doors.get(o.opening_id) is contracts.DoorKind.TERRACE_GLASS
    )
    living = next(r for r in graph.rooms if r.role is contracts.RoomRole.LIVING)
    assert living.storey_index == 1 and not living.in_attic
    assert set(living.wall_ids) == {plan.walls[2].wall_id, terrace.wall_id}
    assert len(living.wall_ids) == len(set(living.wall_ids))

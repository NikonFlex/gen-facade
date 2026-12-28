"""Границы применимости компактного плана."""

import pytest

from lume import contracts, data


def test_compact_never_overwrites_existing_openings():
    from lume.data.compact import CompactSize, compact_windows
    from lume.data.cottages import cottage_plan

    recipe = data.Recipe()
    plan = cottage_plan(recipe, contracts.make_rng(1))
    assert plan.openings
    with pytest.raises(ValueError, match="пустой оболочке"):
        compact_windows(plan, recipe, CompactSize(width_m=7, depth_m=6), 0.3)


def test_second_floor_pair_needs_both_dimensions_and_storeys():
    from lume.data.compact import CompactSize

    for levels, width, depth in ((1, 6, 6), (2, 5.9, 6), (2, 6, 5.9)):
        size = CompactSize(width_m=width, depth_m=depth, paired_bedrooms=True)
        with pytest.raises(ValueError, match="Для двух спален"):
            data.RichHouseOptions(compact=size, recipe=data.Recipe(full_storeys=levels))
    boundary = CompactSize(width_m=6, depth_m=6, paired_bedrooms=True)
    assert (
        data.RichHouseOptions(compact=boundary, recipe=data.Recipe(full_storeys=2)).compact
        == boundary
    )


def test_attic_requires_side_gables():
    from lume.data.compact import CompactSize

    for roof, depth in ((contracts.RoofKind.HIP, 6), (contracts.RoofKind.GABLE, 6.1)):
        with pytest.raises(ValueError, match="боковые фронтоны"):
            data.RichHouseOptions(
                compact=CompactSize(width_m=6, depth_m=depth),
                recipe=data.Recipe(roof=roof, has_attic=True),
            )

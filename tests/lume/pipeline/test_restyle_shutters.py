"""Размер створки при смене стиля дома с широкими проёмами."""

import pytest

from lume import contracts
from lume.contracts.style_palettes import get_style_rule
from lume.pipeline import editing


@pytest.mark.parametrize(("width", "leaf"), [(1.8, 0.9), (2.4, 1.2), (2.5, 1.2)])
def test_restyle_shutter_width_matches_capacity(width, leaf):
    opening = contracts.PlanOpening(
        opening_id="living",
        wall_id="front",
        offset_m=2,
        width_m=width,
        sill_m=0.8,
        height_m=1.5,
        is_main_entrance=False,
    )
    rule = get_style_rule(8)
    detail = editing._joinery(opening, rule, {46}, set())
    assert detail.shutter_leaf_width_m == leaf
    assert editing._joinery(opening, rule, {46}, {46}).shutter_leaf_width_m == 0

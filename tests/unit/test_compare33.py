"""Проверка 3D независимо от кода экспорта."""

import pytest

from tools.hybrid.fresh import compare33


def test_volume_crosscheck():
    elements = [
        dict(cls="window", x_m=1.0, y_m=2.0, w_m=1.0, h_m=1.0, variant={"cols": 2, "rows": 1})
    ]
    openings = [dict(cls="window", x0=1.0, y0=2.0, x1=2.0, y1=3.0, cols=2, rows=1)]
    assert compare33.wall_delta(elements, openings) == 0
    openings[0]["x1"] = 2.25
    assert compare33.wall_delta(elements, openings) == 0.25
    openings[0]["rows"] = 2
    with pytest.raises(ValueError):
        compare33.wall_delta(elements, openings)
    with pytest.raises(ValueError):
        compare33.wall_delta(elements, [])


def test_slope_has_separate_visible_height():
    from collections import Counter

    differences = Counter()
    elements = [dict(cls="window", x_m=1.0, y_m=2.0, w_m=1.0, h_m=1.0, variant={"kind": "slope"})]
    openings = [dict(cls="window", x0=1.0, y0=2.0, x1=2.0, y1=2.75, cols=1, rows=1)]
    assert compare33.wall_delta(elements, openings, differences) == 0.25
    assert differences == {"slope": 1}


def test_derived_elements():
    from types import SimpleNamespace

    f = SimpleNamespace(elements=[SimpleNamespace(cls="porch"), SimpleNamespace(cls="window")])
    g = SimpleNamespace(elements=[SimpleNamespace(cls="window")])
    assert compare33.decor_delta(f, g) == ({"porch": 1}, {})
    assert compare33.decor_delta(g, f) == ({}, {"porch": 1})

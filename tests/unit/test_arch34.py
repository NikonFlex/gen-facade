"""Проверки 3.4 сравнивают проёмы только внутри своей стены и этажа."""

from tools.hybrid.fresh.arch34.release import diagnose


def test_partial_axis_and_unavailable():
    openings = [{"kind": "window", "u": u, "b": b, "t": b + 1.5, "width": 1.2}
                for u, b in [(2, 1), (2, 4), (5, 4)]]
    h = {"c": {"floors": 2, "base": .45, "level": 3},
         "walls": [{"length": 8, "openings": openings}]}
    checks = diagnose(h)
    assert len(checks) == 14
    assert checks["window_vertical_axes"] == [1, 2]
    h["walls"][0]["openings"] = openings[:1]
    assert diagnose(h)["window_vertical_axes"] == [0, 0]

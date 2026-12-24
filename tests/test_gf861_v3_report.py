import pytest

from tools.hybrid.gf861.v3.analysis import summary


def test_paired_estimate_identical_units():
    rows = [{m: {"joint": i % 2} for m in summary.METHODS} for i in range(12)]
    est = summary.estimate(rows)
    assert est["full-random"]["joint"] == [0, 0, 0]
    assert est["full"]["joint"][0] == 0.5
    with pytest.raises(ValueError):
        summary.estimate(rows[:11])


def test_niche_ignores_coordinates_and_counts_only_actual_habitable_windows():
    zones = {"1-1": "living", "1-2": "bath"}
    win = {"room": "1-1", "floor": 1, "wall": 0, "u": 1.5}
    result = {"project": {"input": {"roof": "flat"}}, "windows": [win]}
    first = summary.niche(zones, result)
    win["u"] += 0.4
    result["windows"].append(dict(win, room="1-2"))
    assert first == summary.niche(zones, result)
    result["windows"].append(win)
    assert first != summary.niche(zones, result)

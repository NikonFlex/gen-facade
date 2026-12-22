"""Контроль разбиения и бюджета gf#782."""

import pytest

from tools.hybrid.gf5 import cohort


def test_scaled_neighbours():
    # Даже с новым масштабом, начальной вершиной и зеркалом.
    a = [(0, 0), (12, 0), (12, 8), (0, 8)]
    b = [(0, 16), (0, 0), (25, 0), (25, 16)]
    c = [(0, 16), (0, 0), (35, 0), (35, 16)]
    assert cohort.near(a, b)
    assert not cohort.near(a, c)
    assert not cohort.near(a, b + [(5, 15)])


def test_missing_house(tmp_path):
    with pytest.raises(FileNotFoundError):
        cohort.house(tmp_path, "train", 1)

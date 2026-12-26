"""TDD-тесты исправленного среза блока 1 gf#863 (без clip)."""

import math

import numpy
import pytest

from tools.hybrid.gf863.metric.corrected import (
    axis_jitter_aligned_trajectory,
    disk_noise_2cm_noclip,
    find_aligned_upper_windows,
    find_rhythm_groups,
    horizon_break_noclip_trajectory,
    rhythm_break_3plus_trajectory,
)


def _walls_with_non3m_height() -> list[dict]:
    # Намеренно ставим y выше 3.0 м на этаже 0 (имитация высокого реального дома/цоколя).
    return [
        {
            "length": 12.0,
            "floors": 2,
            "windows": [
                {"x": 1.0, "y": 2.2, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 0},
                {"x": 4.5, "y": 2.2, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 0},
                {"x": 8.0, "y": 2.2, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 0},
                # Выровнено по оси с окном x=1.0 (разница центров 0.05 <= 0.15).
                {"x": 1.05, "y": 5.5, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 1, "row": 0},
            ],
        },
        {
            "length": 8.0,
            "floors": 2,
            "windows": [
                {"x": 2.0, "y": 1.0, "w": 1.0, "h": 1.4, "shape": "rect", "floor": 0, "row": 1},
                {"x": 5.0, "y": 1.0, "w": 1.0, "h": 1.4, "shape": "rect", "floor": 0, "row": 1},
            ],
        },
    ]


def test_disk_noise_noclip_stays_within_euclidean_disk() -> None:
    walls = _walls_with_non3m_height()
    rng = numpy.random.default_rng(8631)
    noisy, deltas = disk_noise_2cm_noclip(walls, rng)
    assert len(deltas) == 6
    for d in deltas:
        dist = math.hypot(d["dx"], d["dy"])
        assert dist <= 0.02 + 1e-12
        orig_win = walls[d["w"]]["windows"][d["o"]]
        new_win = noisy[d["w"]]["windows"][d["o"]]
        assert new_win["x"] == pytest.approx(orig_win["x"] + d["dx"], abs=1e-12)
        assert new_win["y"] == pytest.approx(orig_win["y"] + d["dy"], abs=1e-12)


def test_horizon_break_noclip_zero_level_exact_and_no_clamp() -> None:
    walls = _walls_with_non3m_height()
    traj = horizon_break_noclip_trajectory(walls)
    assert len(traj) == 6
    assert traj[0]["level"] == 0.0
    assert traj[0]["deltas"] == []
    assert traj[0]["walls"][0]["windows"][0]["y"] == pytest.approx(2.2, abs=1e-12)
    # На последнем уровне 0.70 верхнее окно (y=2.2, h=1.5) сдвинулось на +0.70 без clip к 3.0.
    assert traj[-1]["walls"][0]["windows"][0]["y"] == pytest.approx(2.9, abs=1e-12)


def test_axis_jitter_aligned_shifts_only_upper_aligned_windows() -> None:
    walls = _walls_with_non3m_height()
    pairs = find_aligned_upper_windows(walls)
    assert len(pairs) == 1
    assert pairs[0]["w"] == 0 and pairs[0]["upper_o"] == 3 and pairs[0]["lower_o"] == 0
    traj, _ = axis_jitter_aligned_trajectory(walls, numpy.random.default_rng(8631))
    assert len(traj) == 6
    assert traj[0]["deltas"] == []
    for pt in traj[1:]:
        assert len(pt["deltas"]) == 1
        assert pt["deltas"][0]["o"] == 3
    # Нижнее окно не сдвинулось.
    assert traj[-1]["walls"][0]["windows"][0]["x"] == pytest.approx(1.0, abs=1e-12)


def test_rhythm_break_3plus_ignores_walls_with_fewer_than_3_windows() -> None:
    walls = _walls_with_non3m_height()
    groups = find_rhythm_groups(walls)
    assert groups == [(0, 0, [0, 1, 2])]
    traj, meta = rhythm_break_3plus_trajectory(walls)
    assert len(meta) == 1
    assert len(traj) == 6
    # Стена 1 (2 окна на этаже 0) не затронута.
    assert traj[-1]["walls"][1]["windows"][0]["x"] == pytest.approx(2.0, abs=1e-12)
    assert traj[-1]["walls"][1]["windows"][1]["x"] == pytest.approx(5.0, abs=1e-12)
    # Верхнее окно на стене 0 (этаж 1, 1 окно) не затронуто.
    assert traj[-1]["walls"][0]["windows"][3]["x"] == pytest.approx(1.05, abs=1e-12)

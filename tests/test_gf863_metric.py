"""TDD-тесты блока 1 gf#863: FGW-метрика сходства домов, бейзлайны и возмущения."""

import time

import numpy
import pytest

from tools.hybrid.gf863.metric import build_graph, distance, fgw_details
from tools.hybrid.gf863.metric.baselines import (
    all_metrics,
    glazing_ratio,
    raster_l1,
    svd_regularity,
    window_count,
)
from tools.hybrid.gf863.metric.fgw import project_transport_plan
from tools.hybrid.gf863.metric.perturb import (
    axis_jitter_trajectory,
    cyclic_shift,
    deletion_trajectory,
    horizon_break_trajectory,
    rhythm_break_trajectory,
    room_use_swap_trajectory,
)
from tools.hybrid.gf863.metric.run import paired_bootstrap, spearman_rho


def _sym_house() -> list[dict]:
    """Симметричный 4-стенный дом (проверка, что pi не застревает в равномерной матрице)."""
    return [
        {
            "length": 10.0,
            "floors": 2,
            "windows": [
                {
                    "x": 2.0,
                    "y": 0.9,
                    "w": 1.2,
                    "h": 1.5,
                    "shape": "rect",
                    "floor": 0,
                    "row": 4 + i,
                    "use": "living",
                },
                {
                    "x": 2.0,
                    "y": 3.9,
                    "w": 1.2,
                    "h": 1.5,
                    "shape": "rect",
                    "floor": 1,
                    "row": 8 + i,
                    "use": "bedroom",
                },
            ],
        }
        for i in range(4)
    ]


def _asym_house() -> list[dict]:
    """Асимметричный дом с жилой комнатой и санузлом."""
    return [
        {
            "length": 12.0,
            "floors": 2,
            "windows": [
                {
                    "x": 1.5,
                    "y": 0.9,
                    "w": 1.6,
                    "h": 1.5,
                    "shape": "rect",
                    "floor": 0,
                    "row": 4,
                    "use": "living",
                },
                {
                    "x": 6.5,
                    "y": 0.9,
                    "w": 1.6,
                    "h": 1.5,
                    "shape": "rect",
                    "floor": 0,
                    "row": 5,
                    "use": "living",
                },
                {
                    "x": 1.5,
                    "y": 3.9,
                    "w": 1.6,
                    "h": 1.5,
                    "shape": "rect",
                    "floor": 1,
                    "row": 6,
                    "use": "bedroom",
                },
                {
                    "x": 6.5,
                    "y": 3.9,
                    "w": 0.8,
                    "h": 0.9,
                    "shape": "round",
                    "floor": 1,
                    "row": 7,
                    "use": "bath",
                },
            ],
        },
        {
            "length": 8.0,
            "floors": 2,
            "windows": [
                {
                    "x": 2.0,
                    "y": 0.9,
                    "w": 1.2,
                    "h": 1.5,
                    "shape": "arch",
                    "floor": 0,
                    "row": 8,
                    "use": "kitchen",
                },
                {
                    "x": 5.0,
                    "y": 0.9,
                    "w": 0.8,
                    "h": 0.9,
                    "shape": "rect",
                    "floor": 0,
                    "row": 9,
                    "use": "bath",
                },
            ],
        },
        {
            "length": 12.0,
            "floors": 2,
            "windows": [
                {
                    "x": 4.0,
                    "y": 0.9,
                    "w": 1.4,
                    "h": 1.5,
                    "shape": "rect",
                    "floor": 0,
                    "row": 10,
                    "use": "living",
                },
            ],
        },
        {
            "length": 8.0,
            "floors": 2,
            "windows": [],
        },
    ]


def _empty_windows_house(base: list[dict]) -> list[dict]:
    return [{"length": w["length"], "floors": w["floors"], "windows": []} for w in base]


def test_projection_exact_feasibility_and_symmetry() -> None:
    rng = numpy.random.default_rng(8631)
    p_a = rng.uniform(0.1, 1.0, size=7)
    p_a /= p_a.sum()
    p_b = rng.uniform(0.1, 1.0, size=11)
    p_b /= p_b.sum()
    raw_pi = rng.uniform(0.0, 1.0, size=(7, 11))
    proj = project_transport_plan(raw_pi, p_a, p_b)
    assert numpy.all(proj >= 0.0)
    assert numpy.max(numpy.abs(proj.sum(axis=1) - p_a)) <= 1e-12
    assert numpy.max(numpy.abs(proj.sum(axis=0) - p_b)) <= 1e-12

    proj_t = project_transport_plan(raw_pi.T, p_b, p_a)
    assert numpy.max(numpy.abs(proj - proj_t.T)) <= 1e-12


def test_fgw_self_zero_symmetry_cyclic_shift_and_empty() -> None:
    sym = _sym_house()
    asym = _asym_house()
    empty = _empty_windows_house(asym)

    assert distance(sym, sym) == pytest.approx(0.0, abs=1e-4)
    assert distance(asym, asym) == pytest.approx(0.0, abs=1e-4)
    assert distance([], []) == pytest.approx(0.0, abs=1e-9)
    assert distance([], asym) > 0.0
    assert distance(empty, asym) > 0.0

    d_ab = distance(sym, asym)
    d_ba = distance(asym, sym)
    assert d_ab > 0.0
    assert abs(d_ab - d_ba) <= 1e-9

    for shift in range(len(asym)):
        shifted = cyclic_shift(asym, shift)
        assert distance(shifted, asym) == pytest.approx(0.0, abs=1e-4)

    det = fgw_details(sym, asym)
    assert det["marginal_err"] <= 1e-12
    assert det["distance"] == pytest.approx(d_ab, abs=1e-12)


def test_optional_use_defaults_to_unknown_and_room_swap_changes_fgw() -> None:
    no_use = [
        {
            "length": 10.0,
            "floors": 1,
            "windows": [
                {"x": 2.0, "y": 0.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 2}
            ],
        }
    ]
    g = build_graph(no_use)
    assert g.use_codes[1] == "unknown"

    asym = _asym_house()
    traj = room_use_swap_trajectory(asym, numpy.random.default_rng(8631))
    assert len(traj) >= 5
    d0 = distance(asym, traj[0]["walls"])
    d_last = distance(asym, traj[-1]["walls"])
    assert d0 == pytest.approx(0.0, abs=1e-4)
    assert d_last > d0 + 1e-3


def test_fgw_toy_speed_and_baselines() -> None:
    sym = _sym_house()
    asym = _asym_house()
    empty = _empty_windows_house(asym)

    # Разогрев и быстрый замер скорости на toy-доме.
    _ = distance(sym, asym)
    t0 = time.perf_counter()
    for _ in range(10):
        _ = distance(sym, asym)
    avg_ms = (time.perf_counter() - t0) * 100.0
    assert avg_ms < 50.0  # с запасом на CPU steal в CI

    assert svd_regularity(empty) == pytest.approx(0.0, abs=1e-12)
    assert window_count(empty) == 0
    assert glazing_ratio(empty) == pytest.approx(0.0, abs=1e-12)
    assert raster_l1(asym, asym) == pytest.approx(0.0, abs=1e-12)
    m = all_metrics(asym, empty, svd_orig=svd_regularity(asym))
    assert m["fgw"] > 0.0
    assert m["svd_raw"] == pytest.approx(0.0, abs=1e-12)
    assert m["window_count_diff"] > 0.0


def test_perturb_trajectories_shapes_and_stats() -> None:
    asym = _asym_house()
    rng = numpy.random.default_rng(8631)
    assert len(deletion_trajectory(asym, rng)) == 11
    assert len(axis_jitter_trajectory(asym, rng)) == 6
    assert len(horizon_break_trajectory(asym, rng)) == 6
    assert len(rhythm_break_trajectory(asym, rng)) == 6

    assert spearman_rho([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]) == 0.0
    assert spearman_rho([0.0, 1.0, 2.0], [0.0, 0.5, 1.0]) == pytest.approx(1.0, abs=1e-12)
    assert spearman_rho([0.0, 1.0, 1.0, 2.0], [0.0, 1.0, 1.0, 2.0]) == pytest.approx(1.0, abs=1e-12)

    boot = paired_bootstrap([0.8, 0.9, 0.7], [0.1, 0.2, 0.1])
    assert boot["lo"] > 0.0
    assert boot["wins"] == 3
    assert boot["losses"] == 0
    assert boot["ties"] == 0

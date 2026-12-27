"""Сверка с Radiance и парный слепой эксперимент на двух методах."""

import math

import pytest

from lume.contracts import make_rng


def test_radiance_pairs_by_id_keeps_outlier_and_midranks() -> None:
    from lume.bench.studies import calibrate_radiance

    expected = {"a": 1, "b": 2, "c": 2, "d": 4}
    measured = {"d": 400, "b": 2, "c": 1, "a": 0}
    report = calibrate_radiance(expected, measured, 2)
    assert report.spearman == pytest.approx(math.sqrt(0.9))
    assert report.relative_errors == {"a": 1, "b": 0, "c": 0.5, "d": 99}
    assert report.agreement == 0.75
    assert report.mean_relative_error == 25.125


def test_radiance_zero_and_invalid_rows() -> None:
    from lume.bench.studies import calibrate_radiance

    zeros = {"x": 0, "y": 0}
    identical = calibrate_radiance(zeros, zeros, 1)
    assert identical.spearman is None and identical.mean_relative_error == 0
    assert calibrate_radiance(zeros, {"x": 1, "y": 0}, 1).mean_relative_error == math.inf
    for bad in [{}, {"x": 1}, {"z": 0, "y": 0}, {"x": -1, "y": 0}, {"x": 0, "y": math.nan}]:
        with pytest.raises(ValueError):
            calibrate_radiance(zeros, bad, 1)
    with pytest.raises(ValueError):
        calibrate_radiance({}, {}, 0)
    with pytest.raises(ValueError):
        calibrate_radiance(zeros, zeros, math.inf)


def test_blinded_pairs_decode_sides_and_keep_draws() -> None:
    from lume.bench.studies import Choice, Vote, analyze_2afc

    left = Vote(True, Choice.LEFT)
    right = Vote(False, Choice.RIGHT)
    votes = [left, right, right, left, Vote(False, Choice.LEFT), Vote(True, Choice.TIE)]
    result = analyze_2afc(votes, make_rng(77))
    assert (result.wins, result.losses, result.ties) == (4, 1, 1)
    assert result.score == 0.75 and result.sign_p == 0.375
    assert result.davidson_odds == 4 and result.tie_parameter == 0.5
    low, high = result.interval_95
    assert 0 <= low < result.score < high <= 1
    assert result == analyze_2afc(votes, make_rng(77))


def test_unidentified_and_unanimous_pairs() -> None:
    from lume.bench.studies import Choice, Vote, analyze_2afc

    rng = make_rng(1)
    tied = analyze_2afc([Vote(False, Choice.TIE)] * 3, rng)
    assert tied.ties == 3 and tied.score == 0.5 and tied.sign_p == 1
    assert tied.davidson_odds is None and tied.tie_parameter is None
    wins = analyze_2afc([Vote(True, Choice.LEFT)] * 6, rng)
    assert wins.sign_p == 1 / 32 and wins.davidson_odds == math.inf
    assert wins.interval_95 == (1, 1)
    with pytest.raises(ValueError):
        analyze_2afc([], rng)
    with pytest.raises(ValueError):
        Vote(1, "unknown")

import numpy
import pytest

from tools.hybrid.gf813 import rhythm


def test_axes_and_gaps_are_independent():
    base = numpy.array([[0, 100], [300, 400], [600, 700]], float)
    assert rhythm.change(base, base + 10) == pytest.approx([0, 0])
    moved = base.copy()
    moved[1] += 10
    assert rhythm.change(base, moved) == pytest.approx([20, 20])
    wider = base.copy()
    wider[0] += [-10, 10]
    assert rhythm.change(base, wider) == pytest.approx([0, 10])
    assert rhythm.change(moved, base) == pytest.approx([-20, -20])
    with pytest.raises(ValueError):
        rhythm.change(base[:2], base[:2])


def test_inward_motions_are_decoded_with_opposite_signs():
    assert rhythm.decode(numpy.array([10, -10, -5, -5])).tolist() == [[10, 10], [-5, 5]]
    with pytest.raises(ValueError):
        rhythm.decode(numpy.array([10, numpy.nan]))


def test_warning_is_not_permission():
    from tools.hybrid.gf813 import report

    cut = dict(cnn=[7, 8], template=[7, 10])
    assert report.advice(dict(cnn=[7, 0], template=[0, 10]), cut) == "review"
    assert report.advice(dict(cnn=[0, 8], template=[0, 10]), cut) == "alarm"
    assert report.advice(dict(cnn=[0, -10], template=[0, -8]), cut) == "quiet"
    with pytest.raises(ValueError):
        report.advice(dict(cnn=[numpy.nan, 0], template=[0, 0]), cut)


def test_separate_small_and_material_changes():
    from tools.hybrid.gf813 import report

    cut = dict(cnn=[7, 8], template=[7, 10])
    rows = [
        dict(truth=[0, v], cnn=[0, p], template=[0, p], id="one")
        for v, p in [(0, 0), (5, 9), (10, 9), (15, 0)]
    ]
    stats = report.score(rows, cut)
    assert stats["small"] == 1
    assert stats["cnn"]["either"]["fp"] == 1
    assert stats["cnn"]["either"]["fn"] == 1
    assert stats["cnn"]["missed_any_growth"] == 1


def test_matcher_aligns_the_moving_patch_and_keeps_sign():
    from tools.hybrid.gf813 import match

    frames = numpy.zeros((2, 2, 48, 48), dtype=numpy.uint8)
    frames[:, 0, 22:26] = 200
    frames[0, 1, 18:22] = 200
    frames[1, 1, 26:30] = 200
    features = match.candidates(frames, numpy.zeros(2))
    assert match.SHIFTS[features[:, :, 0].argmin(axis=1)].tolist() == [10, -10]
    assert numpy.isfinite(features).all()


def test_invalid_estimate_requires_review_without_hiding_bad_input():
    base = numpy.array([[0, 100], [300, 360], [600, 700]], float)
    assert rhythm.estimate(base, numpy.array([0, 0, 30, 30, 0, 0])) is None
    with pytest.raises(ValueError):
        rhythm.estimate(base, numpy.full(6, numpy.nan))
    with pytest.raises(ValueError):
        rhythm.change(base, base * numpy.array([1, 0]))

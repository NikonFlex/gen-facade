import pytest

from tools.hybrid.gf87 import vision


def test_specificity_includes_same_view_control():
    assert vision.metrics([1, 0, 0], [1, 1, 1]) == dict(tp=1, tn=0, fp=2, fn=0)
    with pytest.raises(ValueError):
        vision.metrics([1], [])


def test_detector_splits_and_same_picture():
    import numpy

    from tools.hybrid.gf87 import detector

    pic = numpy.zeros((224, 224, 3), dtype=numpy.float64)
    assert not detector.features(pic, pic).any()
    assert detector.features(pic, pic + 1).sum() > 0
    with pytest.raises(ValueError):
        detector.check_split(
            [dict(split="train", house="h", image="x"), dict(split="test", house="h", image="y")]
        )
    with pytest.raises(ValueError):
        detector.check_split(
            [dict(split="train", house="h", image="x"), dict(split="test", house="g", image="x")]
        )

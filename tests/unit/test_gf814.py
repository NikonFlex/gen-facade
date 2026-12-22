import numpy
import pytest

from tools.hybrid.gf814 import search


def test_order_uses_best_joint_path():
    # Two local favourites would collide. The earlier window can move left instead.
    a = numpy.array([[0, 100], [100, 200]])
    b = numpy.array([[120, 220], [220, 320]])
    assert search.align([a, b], [numpy.array([3, 5]), numpy.array([4, 0])]) == [0, 0]
    with pytest.raises(ValueError):
        search.align([a[1:], b[:1]], [numpy.array([5]), numpy.array([4])])


def test_candidate_grid_reaches_far_beyond_old_crop():
    options = search.candidates([200, 300], 800)
    assert [360, 460] in options.tolist()
    assert [190, 310] in options.tolist()
    assert options.min() >= 0 and options.max() <= 800
    assert (options[:, 1] > options[:, 0]).all()


def test_recover_only_needs_original_geometry_and_rasters():
    from tools.hybrid.gf814 import predict

    frame = numpy.ones((160, 360), dtype=numpy.float32)
    frame[50:100, 70:110] = 0
    source = {"kind": "window", "b": 1, "t": 2.25, "u": 1.75, "width": 1}
    door = dict(source, kind="entry", u=6)
    wall = {"before": [source, door], "wall": {"length": 8}, "config": {"level": 3}}
    result = predict.recover(search.network(), wall, (frame, numpy.roll(frame, 64, axis=1)))
    assert result["template"] == [[285, 385], None]
    assert result["local"][0][0] <= 155
    assert result["net"][1] is None

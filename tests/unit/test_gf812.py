import numpy
import pytest

from tools.hybrid.gf812 import critic


def test_registration_signed_motion_and_common_shift():
    frames = numpy.zeros((2, 2, 48, 48), dtype=numpy.uint8)
    frames[:, 0, 23:26] = 220
    frames[0, 1, 19:22] = 220
    frames[1, 1, 27:30] = 220
    assert critic.register(frames).tolist() == [10, -10]
    assert critic.gap(numpy.array([[10, 10], [10, -10]])).tolist() == [0, 20]
    assert critic.register(numpy.zeros_like(frames)).tolist() == [0, 0]


def test_cutoff_and_split():
    assert critic.calibrate([True, False], [9, 3]) == 9
    assert critic.counts([True, False, True], [9, 9, 3], 9)["fn"] == 1
    with pytest.raises(ValueError):
        critic.guard([dict(id="one", key="A", split="fit"), dict(id="two", key="A", split="hold")])


def test_pixel_only_prediction():
    pair = numpy.zeros((2, 2, 48, 48), dtype=numpy.uint8)
    net = critic.network()
    assert critic.predict(net, pair).shape == (2,)
    assert all(v.grad is None for v in net.parameters())
    with pytest.raises(ValueError):
        critic.predict(net, pair[:, :, :30])

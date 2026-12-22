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


def test_replay_counts_facades_and_abstains_without_pairs():
    from tools.hybrid.gf812 import report

    docs = [dict(id="one", group="line"), dict(id="two", group="clean")]
    rows = [
        dict(id="one", truth=t, cnn=[0, d], template=[0, d]) for t, d in [(False, 0), (True, 15)]
    ]
    replay = report.by_facade(docs, rows, dict(cnn=8, template=8))
    assert replay["cnn"]["tp"] == 1
    assert replay["cnn"]["tn"] == 0
    assert replay["unavailable"] == ["two"]
    with pytest.raises(ValueError):
        report.by_facade(docs, rows[:1], dict(cnn=8, template=8))


def test_identical_patch_only_is_zeroed():
    from tools.hybrid.gf812 import audit

    pixels = numpy.zeros((2, 2, 48, 48), dtype=numpy.uint8)
    pixels[1, 1, 1, 1] = 1
    raw = numpy.array([[8.0, 9.0]])
    assert audit.identity_rule(raw, pixels).tolist() == [[0, 9]]
    assert raw.tolist() == [[8, 9]]


def test_incomplete_menu_is_rejected():
    from tools.hybrid.gf812 import audit

    with pytest.raises(ValueError):
        audit.require_menu([dict(split="menu", id="only")])


def test_review_does_not_silently_clear_a_disagreement():
    from tools.hybrid.gf812 import audit

    limits = {"cnn": 5, "template": 10}
    assert audit.advice(dict(cnn=4, template=15), limits) == "review"
    assert audit.advice(dict(cnn=5, template=10), limits) == "break"
    assert audit.advice(dict(cnn=0, template=0), limits) == "quiet"
    with pytest.raises(ValueError):
        audit.advice(dict(cnn=float("nan"), template=0), limits)

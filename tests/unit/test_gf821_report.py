import pytest
from PIL import Image

from tools.hybrid.gf821.report import pair_stats, screen


def test_signal_needs_area_and_contrast():
    black = Image.new("RGB", (10, 4))
    assert screen(black, Image.new("RGB", black.size, (32, 0, 0))) == dict(
        pixels=40, mean=32, weak=False
    )
    low = Image.new("RGB", black.size, (0, 0, 31))
    assert screen(black, low)["weak"]
    small = Image.new("RGB", black.size, "white")
    small.putpixel((0, 1), (7, 7, 7))
    assert screen(black, small)["weak"]
    with pytest.raises(ValueError):
        screen(black, Image.new("RGB", (11, 4)))


def test_same_window_success_requires_both_answers():
    pair = dict(yes=True, found=True, image="full", removed="without", opening=0, job="caps")
    minus = dict(yes=False, found=False, image="without", opening=0, job="caps")
    assert pair_stats([[minus, pair]])["both"] == 1
    assert pair_stats([[pair, dict(minus, found=True)]])["both"] == 0
    for bad in ([pair, pair], [pair], [pair, dict(minus, opening=2)]):
        with pytest.raises(ValueError):
            pair_stats([bad])

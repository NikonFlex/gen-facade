import pytest
import torch
from PIL import Image, ImageDraw

from tools.hybrid.gf821.change import difference, metrics


def test_label_does_not_enter_features():
    old = Image.new("RGB", (192, 160))
    new = old.copy()
    box = dict(u=2, width=1.5, b=1, t=2.5)
    ImageDraw.Draw(new).rectangle((70, 32, 132, 38), fill="white")
    x, guess = difference(old, new, dict(box, job="shutters"))
    assert guess == "caps"
    assert torch.equal(difference(old, new, dict(box, job="flowers"))[0], x)
    assert difference(old, old, box)[1] == "same"
    with pytest.raises(ValueError):
        difference(old, old.crop((0, 0, 10, 10)), box)


def test_wrong_decoration_is_not_a_hit():
    assert metrics([("flowers", "caps", "same"), ("caps", "caps", "caps")]) == dict(
        total=2, correct=1, wrong=1, missed=0, false_alarm=1, both=0
    )

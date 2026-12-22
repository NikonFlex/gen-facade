from PIL import Image

from tools.hybrid.gf818 import vision


def test_window_coordinates_use_bottom_left_origin_and_ignore_label():
    image = Image.new("RGB", (200, 150))
    image.paste("white", (34, 88, 86, 104))
    area = dict(u=1, b=1, width=1)
    chip = vision.crop(image, dict(area, yes=False))
    assert chip.shape == (3, 16, 48)
    assert chip.min() == 1
    assert (vision.crop(image, dict(area, yes=True)) == chip).all()
    assert vision.crop(image, dict(area, u=3)).max() == 0


def test_vertical_edges_survive_brightness_changes():
    import torch

    from tools.hybrid.gf818 import paired

    x = torch.zeros(1, 3, 16, 48)
    x[:, :, 8:] = 0.6
    edges = paired.Edges()
    assert torch.allclose(edges(x)[:, 1:], edges(x + 0.2)[:, 1:], atol=1e-6)
    assert edges(x)[:, 1:].abs().max() > 0

from tools.hybrid.gf863.sensitivity import mask


def test_distinct_classes_and_crop():
    a = dict(length=4, windows=[dict(x=0, y=0, w=2, h=2, shape="rect")])
    b = dict(length=4, windows=[dict(x=0, y=0, w=2, h=2, shape="round")])
    assert (mask(a, 4) ^ mask(b, 4)).sum() == 2 * 128 * 128
    a["windows"][0]["x"] = -3
    assert mask(a, 4).sum() == 0

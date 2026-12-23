from tools.hybrid.gf861 import freeze


def test_rejects_mirrored_shifted_and_scaled_contours():
    old = [[0, 0], [1, 0], [1, 3], [0, 3]]
    index = freeze.Index()
    index.add(old, "old")
    assert index.duplicate([[3, 0], [3, 1], [6, 1], [6, 0]])
    assert index.duplicate([[0, 0], [2, 0], [2, 6], [0, 6]])
    assert not index.duplicate([[0, 0], [2, 0], [2, 7], [0, 7]])

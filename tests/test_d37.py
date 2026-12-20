import pytest

pytestmark = pytest.mark.slow
torch = pytest.importorskip("torch")
from tools.hybrid.fresh.d37 import rotations, swap  # noqa: E402


def test_same_house_four_headings():
    x = torch.arange(28).reshape(2, 14)
    before = x.clone()
    turns = list(rotations(x))
    assert len(turns) == 4
    for i, t in enumerate(turns):
        assert torch.equal(t[:, 6:10], before[:, 6:10].roll(i, 1))
        assert torch.equal(t[:, :6], before[:, :6])
        assert torch.equal(t[:, 10:], before[:, 10:])
    assert torch.equal(x, before)


def test_swap_only_roof_trim():
    p = dict(main="a", roof="b", trim="c", plinth="d", accent="e")
    assert swap(p) == dict(main="a", roof="c", trim="b", plinth="d", accent="e")
    assert p["roof"] == "b"

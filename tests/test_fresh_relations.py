"""D11. Изоляция ответов, инвариантность и контроль агрегации."""
import pytest

from tools.hybrid.fresh.apertures import generate, pad

pytestmark = pytest.mark.slow
torch = pytest.importorskip("torch")
from tools.hybrid.fresh.relations import METHODS, Model, alternate, grouped  # noqa: E402


def batch():
    return tuple(torch.from_numpy(t) for t in pad([generate('validation', i)
                                                   for i in range(5)]).values())


def test_groups():
    data = torch.tensor([[[1.], [3.], [5.], [24.]]])
    groups = torch.tensor([[2, 1, 2, 2]])
    valid = torch.tensor([[True, True, True, False]])
    assert grouped(data, groups, valid)[0, :3, 0].tolist() == [3., 3., 3.]


def test_hidden_and_order():
    x, y, valid = batch()
    ix = torch.zeros(len(x), dtype=torch.long)
    flag = torch.ones_like(ix, dtype=torch.bool)
    sizes = []
    for kind in METHODS:
        net = Model(kind)
        sizes.append(sum(p.numel() for p in net.parameters()))
        base = net((x, y, valid), ix, flag)
        damaged = y.clone()
        damaged[:, 1:] += 30
        assert torch.equal(net((x, damaged, valid), ix, flag), base)
        assert torch.equal(net((x, y, valid), ix, ~flag), net((x, -y, valid), ix, ~flag))
        rev = net((x.flip(1), y.flip(1), valid.flip(1)), ix+x.size(1)-1, flag)
        torch.testing.assert_close(rev.flip(1), base)
        altered = x.clone()
        altered[~valid] = 8
        torch.testing.assert_close(net((altered, y, valid), ix, flag)[valid], base[valid])
    assert len(set(sizes)) == 1


def test_alternate():
    x, y, valid = batch()
    a, b, v = alternate((x, y, valid), 1)
    assert torch.equal(a, x) and torch.equal(v, valid)
    assert torch.equal(b, alternate((x, -y, valid), 1)[1])
    low, high = b[valid].unbind(-1)
    assert ((low >= 0) & (high <= x[valid][:, 2]) & (high-low >= .3)).all()


def test_permuted_links():
    from tools.hybrid.fresh.relation_scores import shuffle_links

    data = batch()
    links = shuffle_links(data)
    for row, new, mask in zip(data[0], links, data[2], strict=True):
        assert sorted(row[mask].tolist()) == sorted(new[mask].tolist())
    ix = torch.zeros(len(links), dtype=torch.long)
    flag = torch.zeros_like(ix, dtype=torch.bool)
    graph = Model('graph')
    assert not torch.equal(graph(data, ix, flag), graph(data, ix, flag, links))

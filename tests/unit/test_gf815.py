import copy

import pytest
import torch

from tools.hybrid.gf815 import graph


def example():
    a = dict(
        wall=0,
        index=0,
        room="a",
        floor=1,
        length=8,
        area=10,
        height=1.4,
        width=1.2,
        u=2,
        b=0.9,
        t=2.3,
        panes=2,
        role="street",
        use="living",
        to=4,
        axes=[4],
    )
    a["from"] = 0
    b = dict(a, index=1, u=6, to=8, room="b")
    b["from"] = 4
    x = dict(coords=[[[2, 0.9, 2.4, 1.2], [6, 0.9, 2.3, 1.2]]], level=3)
    relations = {key: [] for key in graph.EDGES}
    relations["neighbour"] = [[0, 1]]
    return dict(nodes=[a, b], edges=relations), x


def test_graph_is_order_invariant_and_edges_matter():
    torch.manual_seed(24)
    doc, x = example()
    data = graph.batch([(doc, x)])
    model = graph.Ranker(data.nodes.shape[-1], 3).eval()
    query = torch.ones(1, 3)
    full = model(data, query)
    assert full.shape == (1, 4)
    other = copy.deepcopy(doc)
    other["nodes"].reverse()
    torch.testing.assert_close(full, model(graph.batch([(other, x)]), query))
    empty = data.without_edges()
    assert not torch.allclose(full, model(empty, query))
    assert torch.equal(empty.nodes, data.nodes)
    assert not empty.edges.any()


def test_no_labels_in_graph_and_corrupt_edges_fail():
    doc, x = example()
    data = graph.batch([(doc, x)])
    doc.update(result={"ok": False}, id="leak", actions=[{"result": 1}])
    changed = graph.batch([(doc, x)])
    torch.testing.assert_close(data.nodes, changed.nodes)
    doc["edges"]["axis"] = [[0, 2]]
    with pytest.raises(ValueError):
        graph.batch([(doc, x)])


def test_padded_nodes_do_not_change_prediction():
    doc, x = example()
    other = copy.deepcopy(doc)
    other["nodes"].append(dict(doc["nodes"][0], floor=2))
    small = graph.batch([(doc, x)])
    big = graph.batch([(doc, x), (other, x)])
    model = graph.Ranker(small.nodes.shape[-1], 3).eval()
    torch.testing.assert_close(model(small, torch.ones(1, 3)), model(big, torch.ones(2, 3))[:1])


def test_repeated_contours_rejected():
    from tools.hybrid.gf815 import train

    with pytest.raises(ValueError):
        train.unique([{"key": "x", "id": "a"}, {"key": "x", "id": "b"}])


def test_training_query_cannot_see_own_reply():
    from tools.hybrid.gf88 import network
    from tools.hybrid.gf815 import train

    base = dict(lux=200, a=60, ok=True, garden=False, flags=[True] * 12)
    option = dict(code=5, x=dict.fromkeys(network.KEYS, 1), result=dict(base, garden=True))
    row = dict(base=base, actions=[option])
    x, y = train.contexts(row, 0)
    option["result"] = {"ok": False, "reason": "blocked"}
    x2, y2 = train.contexts(row, 0)
    assert x == x2 and y != y2
    assert len(x) == 12 and len(x[0]) == 55

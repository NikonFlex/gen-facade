import numpy

from tools.hybrid.gf863 import transport
from tools.hybrid.gf863.metric import distance


def walls():
    return [
        dict(
            length=length,
            floors=1,
            windows=[dict(x=0.5, w=1.2, y=0.9, h=1.2, shape="rect", floor=0)],
        )
        for length in (5, 8, 7, 9, 10, 5)
    ]


def test_cycle_and_objective():
    a = walls()
    b = a[:4]
    assert transport.invariant(a, a[2:] + a[:2]) == 0
    assert transport.invariant(a, b) == transport.invariant(b[2:] + b[:2], a[1:] + a[:1])
    store = transport.Witness()
    result = store.compare(a, b)
    assert abs(result["value"] - distance(a, b)) < 1e-12
    assert result["error"] < 1e-9
    assert numpy.isfinite(result["value"])
    assert result["value"] > 0

import numpy

from tools.hybrid.fresh.companion import policies, sample, scenarios


def test_balance():
    a = numpy.zeros((2, 4, 3, 3))
    b = numpy.ones_like(a)
    for s in range(4):
        pairs = [(int(data[0, s, 0, 0]), companion) for data, companion in scenarios(a, b, s)]
        assert sorted(pairs) == [(i, j) for i in range(2) for j in range(4) if j != s]


def test_hidden_targets():
    # Только нулевой рецепт подходит к подсказке. На других стенах второй лучше.
    x = numpy.ones((2, 4, 3, 3), dtype=int)
    x[:, 0, 1:, 1] = 0
    x[:, 1:, 0, 1] = 0
    r = policies(x, 0, 1, 2)
    assert r["all"] == 0 and r["base"] == 1
    assert numpy.isclose(r["same"], 2 / 3)
    x[:, 0, :, 1] = 1
    assert numpy.isclose(policies(x, 0, 1, 2)["all"], 2 / 3)


def test_empty():
    assert not list(sample(numpy.zeros((2, 4, 3, 3)), None, 1))


def test_opposite_and_random():
    data = numpy.ones((2, 4, 3, 3), dtype=int)
    data[:, 0, 1:, 1] = 0
    data[:, 2, 1, 1] = 0
    r = policies(data, 0, 1, 2)
    assert r['opposite'] == r['same'] == 1
    assert numpy.isclose(r['wrong'], 2/3)
    assert numpy.isclose(r['random'], (r['same']+2*r['wrong'])/3)

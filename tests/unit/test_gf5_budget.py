"""Budget and transfer controls for gf#782."""

import pytest

from tools.hybrid.gf5 import budget


def test_rejection_costs_an_attempt():
    gains = {1: 0, 2: 0.1, 3: 0.1, 4: 0.8}
    assert budget.choose(gains, [1, 2, 3, 4], 1) == 0
    assert budget.choose(gains, [1, 2, 3, 4], 3) == 2


def test_uniform_without_replacement():
    assert budget.uniform([0.0, 1.0, 2.0], 2) == pytest.approx(5 / 3)
    assert budget.uniform([0.0, 0.0, 1.0], 1) == pytest.approx(1 / 3)


def test_same_action_ranked_twice():
    with pytest.raises(ValueError):
        budget.choose({1: 0.4, 2: 1.0}, [1, 1], 2)


def test_complementary_search():
    examples = [{1: 1, 2: 0.9, 3: 0.0}, {1: 0.2, 2: 0, 3: 0.7}]
    assert budget.learn_order(examples, True) == [1, 3, 2]
    assert budget.learn_order(examples, False) == [1, 2, 3]


def test_components():
    base = dict(living=100, privateRays=4)
    assert budget.components(base, dict(living=120, privateRays=3)) == pytest.approx(
        dict(light=0.2, privacy=0.25, balance=0.225)
    )
    assert budget.components(base, dict(living=350, privateRays=0))["light"] == 1
    with pytest.raises(ValueError):
        budget.components(dict(living=0, privateRays=1), base)


def test_interval_clusters_by_house():
    from tools.hybrid.gf5 import report

    pair = report.compare([[0, 0, 0], [1, 1, 1]], [[0, 0, 0], [0, 0, 0]])
    assert pair["interval"] == [0, 100]
    assert pair["wins"] == pair["ties"] == 1


def test_incomplete_arm_rejected():
    from tools.hybrid.gf5 import report

    with pytest.raises(ValueError):
        report.organize(["one"], [])


def test_local_loss_despite_static_floor():
    from tools.hybrid.gf5 import report

    before = dict(living=20, privateRays=3, lux={"a": 20, "b": 25}, rays={"a": 3, "b": 0})
    after = dict(living=24, privateRays=2, lux={"a": 24, "b": 23}, rays={"a": 1, "b": 1})
    trial = dict(action=1, ms=50, ok=True, result=after)
    row = dict(base=before, trials=[trial, dict(action=2, ms=2, ok=False)])
    detail = report.inspect_choice(row, dict(action=1, attempts=[2, 1]))
    assert detail == dict(
        lux=4, rays=1, both=True, dimmer=True, exposed=True, checks=2, rejected=1, ms=52
    )


def test_stable_pick():
    from tools.hybrid.gf5 import report

    rows = dict(mlp1=dict(score=1), mlp2=dict(score=1 + 1e-10))
    assert report.pick({3: dict(methods=rows)}, report.NETS) == "mlp1"

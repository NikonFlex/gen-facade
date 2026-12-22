import pytest

from tools.hybrid.gf88 import policy


def example():
    return dict(ok=True, lux=100, garden=False, a=90, flags=[True, False])


def test_priority_and_new_issues():
    base = example()
    out = dict(base, lux=110, garden=True, a=60, flags=[False, True])
    assert policy.value(base, base, 10).s == 0
    assert policy.value(base, out, 10).s == pytest.approx(100)
    assert policy.value(base, out, 15).s == pytest.approx(30 + 70 * 2 / 3)
    assert policy.value(base, out, 10).new == 1
    assert policy.value(base, dict(out, ok=False), 10) is None


def test_decision_is_made_before_revealing_the_result():
    base = example()
    available = {i: dict(delta=i, shift=0) for i in range(1, 6)}
    calls = []

    def act(original, menu, target, history):
        assert len(history) == len(calls)
        assert not any("result" in x for x in menu.values())
        return min(menu)

    def engine(code):
        calls.append(code)
        if code == 1:
            return dict(ok=False, reason="отказ")
        return dict(base, lux=110 if code == 3 else 105, garden=True, a=80 if code == 3 else 100)

    steps = policy.play(base, available, 10, act, engine)
    assert calls == [1, 2, 3, 4]
    assert [s.pick for s in steps] == [0, 2, 3, 3]
    assert list(available) == [1, 2, 3, 4, 5]
    with pytest.raises(ValueError):
        policy.play(base, available, 10, lambda *args: 1, engine)


def test_neural_feedback_and_no_lookahead():
    import torch

    from tools.hybrid.gf88 import network

    base = example()
    x = {key: 1.0 for key in network.KEYS}
    history = [(2, x, dict(ok=False, reason="свет"))]
    a = network.features(base, x, 10, [])
    b = network.features(base, x, 10, history)
    assert a != b
    assert a == network.features(base, {**x, "result": dict(lux=1e9)}, 10, [])
    net = network.model(len(a))
    assert net(torch.tensor([a, b], dtype=torch.float32)).shape == (2, 4)
    assert all(map(torch.isfinite, net(torch.tensor([a], dtype=torch.float32))[0]))


def test_pairing_uses_one_vote_per_house():
    from tools.hybrid.gf88 import evaluate

    a = evaluate.paired([1.0, 1.0, 1.0, -1.0, -1.0, -1.0])
    assert (a["diff"], a["low"], a["high"]) == (0.0, -1.0, 1.0)
    with pytest.raises(ValueError):
        evaluate.paired([1.0, 2.0])


def test_audit_catches_changed_feedback_and_decisions():
    from tools.hybrid.gf88 import audit

    row = dict(
        id="461-h01", base=example(), actions=[dict(code=k, result=example()) for k in range(1, 5)]
    )
    run = dict(steps=[1, 2, 3, 4], pick=0, s=0, a=90, new=0)
    d = dict(house=row["id"], target=5, runs=dict(neural=run))
    live = dict(
        house=row["id"],
        base=example(),
        answers={str(k): example() for k in range(1, 5)},
        target=5,
        **run,
    )
    audit.verify(row, d, live)
    with pytest.raises(ValueError):
        audit.verify(row, d, dict(live, steps=[1, 2, 3, 3]))
    live["answers"]["2"]["lux"] += 1
    with pytest.raises(ValueError):
        audit.verify(row, d, live)


def test_switch_after_failure_and_reserve_last_turn():
    from tools.hybrid.gf88 import second

    x = dict(up=10, dw=0, down=0)
    menu = {8: x, 3: dict(x, up=0, dw=10), 5: dict(x, up=0)}
    failed = [(7, x, dict(ok=False, reason="геометрия"))]
    assert set(second.alternatives(menu, failed)) == {3}
    assert second.propose(example(), menu, 5, failed * 3, first=None) == 5

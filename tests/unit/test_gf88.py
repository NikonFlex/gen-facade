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

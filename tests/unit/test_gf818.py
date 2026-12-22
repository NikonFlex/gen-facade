from tools.hybrid.gf818 import policy


def test_keep_customer_goal_and_improve_only_among_equal_solutions():
    base = dict(lux=100, garden=False, a=60, ok=True, flags=[False] * 12)
    menu = {k: dict(delta=k, shift=0) for k in range(1, 6)}
    replies = {
        1: dict(base, lux=120, garden=True),
        2: dict(base, lux=109, garden=True, a=100),
        3: dict(base, lux=115, garden=True, a=70),
        4: dict(ok=False, reason="декор"),
        5: dict(base, lux=115, garden=True, a=100),
    }
    start = dict(pick=1, s=100, a=60, trace=[dict(code=1, reason="")])
    result = policy.improve((base, menu, 10), start, replies, lambda left, best: min(left))
    assert result["pick"] == 3 and result["s"] == 100
    assert len(result["trace"]) == 4 and len(start["trace"]) == 1
    assert result["trace"][3]["reason"] == "декор"


def test_no_extra_checks_when_no_full_solution_or_perfect_quality():
    for s, a in [(99, 60), (100, 100)]:
        start = dict(pick=1, s=s, a=a, trace=[dict(code=1, reason="")])
        assert policy.improve(({}, {}, 10), start, {}, None) == start


def test_both_filtered_policies_stop_without_an_addressable_finding():
    x = dict(edge=0.6, gap=0.51, aspect=0.2, heads=0.05, glass=0)
    base = dict(flags=[True] * 12)
    policies = policy.policies(base, 5, None, None)
    for name in ("focused", "simple"):
        assert policies[name]({1: x}, []) is None
    base["flags"][8] = False
    assert policy.potential(base, x) == 1
    assert not policy.potential(base, dict(x, glass=1))

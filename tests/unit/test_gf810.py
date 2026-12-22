from tools.hybrid.gf810 import agent


def test_agent_sees_only_safe_previews_then_rolls_back_after_measurement():
    base = dict(ok=True, flags=[True, False], lux=100, garden=False, a=80)
    x = dict(delta=1, shift=0)
    good = dict(base, garden=True)
    bad = dict(good, flags=[False, True], lux=120, a=100)
    actions = [
        dict(code=k, x=x, result=t, issues=issues)
        for k, t, issues in ((1, good, ["вертикаль"]), (2, bad, []), (5, good, []))
    ]
    seen = []

    def first(base, menu, target, history):
        seen.append(dict(menu))
        return next(iter(menu))

    run = agent.attempt(base, actions, 10, first)
    assert seen == [{2: x, 5: x}, {5: x}]
    assert run["pick"] == 5
    assert run["s"] == 30
    assert run["trace"][0]["reason"]

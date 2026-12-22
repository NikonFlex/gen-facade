from tools.hybrid.gf811 import experiment


def test_restricted_menu_and_no_future_answers():
    base = dict(lux=100, flags=[True, False], ok=True, garden=False, a=80)
    x = dict(delta=1, shift=0)
    actions = [
        dict(code=k, x=x, modes=modes, outside=[], issues=[])
        for k, modes in ((1, ["review"]), (2, ["linked", "review"]), (5, ["linked", "review"]))
    ]
    asked = []

    def engine(code):
        asked.append(code)
        return dict(base, garden=True, lux=120 if code == 2 else 100, flags=[code != 2, True])

    def choose(base, menu, target, history):
        assert len(asked) == len(history)
        assert 1 not in menu
        return next(iter(menu))

    run = experiment.trial(base, actions, "linked", 10, choose, engine)
    assert run["pick"] == 5
    assert run["s"] == 30
    assert asked == [2, 5]
    assert run["trace"][0]["reason"]

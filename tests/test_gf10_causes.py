from tools.hybrid.gf10 import causes, report


def test_reasons_separate_conflicts_from_missing_light():
    job = report.JOBS[0]
    base = dict(lux=100)
    low = dict(ok=True, lux=104, finish=dict(plaster=100))
    wrong = dict(ok=True, lux=106, finish=dict(plaster=90))
    assert causes.reason(base, job, []) == "empty"
    assert causes.reason(base, job, [dict(ok=False)]) == "refused"
    assert causes.reason(base, job, [low]) == "light"
    assert causes.reason(base, job, [wrong]) == "finish"
    assert causes.reason(base, job, [low, wrong]) == "conflict"
    assert causes.reason(base, job, [dict(low, lux=105)]) == "full"


def test_exclusive_requires_moved_solution_and_no_stationary_alternative():
    old, new = ((0, 0, 1),), ((0, 0, 2),)
    assert not causes.requires_move(old, [], False)
    assert not causes.requires_move(old, [new], True)
    assert not causes.requires_move(old, [new, old], False)
    assert causes.requires_move(old, [new], False)


def test_losses_are_places_where_edit_succeeded():
    cases = [{"edit": "full", "design": "light"},
             {"edit": "refused", "design": "light"},
             {"edit": "full", "design": "full"}]
    assert causes.losses(cases) == {"light": 1}

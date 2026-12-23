from tools.hybrid.gf10 import choice


def test_gate_needs_multiple_layouts_and_new_solutions():
    assert not choice.enabled({"useful": 11, "full": {"new": 9}})
    assert not choice.enabled({"useful": 17, "full": {}})
    assert choice.enabled({"useful": 12, "full": {"new": 5}})


def test_fixed_prefers_coverage_then_frequency():
    rows = [[True, True, False], [True, True], [False, False, True]]
    assert choice.greedy(rows) == [0, 2, 1]


def test_empty_short_and_refused_positions_count_against_budget():
    assert choice.play([], []) == (0, 0, 0)
    assert choice.play([False, True], [2, 0, 1]) == (0, 1, 2)
    assert choice.play([False] * 4 + [True], list(range(5))) == (0, 0, 4)
    assert choice.play([False, True], [1, 0]) == (1, 1, 1)

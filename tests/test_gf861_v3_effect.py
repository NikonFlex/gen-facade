from tools.hybrid.gf861.v3.analysis import effects


def test_a_repair_can_solve_the_brief_and_still_lose_a_portfolio():
    prior = {"portfolio": [1, 3], "trials": [{"full": False}]}
    after = {"portfolio": [7], "trials": [{"full": True}]}
    counts = effects.compare(prior, after)
    assert counts["gainFull"] == 1
    assert counts["lostPair"] == 1
    assert counts["gainPair"] == 0
    assert counts["lostFull"] == 0

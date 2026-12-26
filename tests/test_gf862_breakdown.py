from tools.hybrid.gf862.core.breakdown import describe


def test_openings_counted_with_exceptions_and_empty_house():
    sample = dict(max_err_m=0.05, hard_max_err_m=0.4, is_head_exception=True)
    total = describe([dict(losses=0, openings=[sample]), dict(losses=0, openings=[])])
    assert total["p95"] == 0.05 and total["hard95"] == 0.4
    assert total["empty"] == total["exceptions"] == 1
    assert describe([dict(losses=1, openings=[])])["p95"] is None

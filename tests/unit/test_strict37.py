from genfacade.schema import Split
from tools.hybrid.fresh.arch37 import strict


def test_remove_all_direct_neighbours_including_boundary():
    rows = [dict(id="val", split=Split.VAL)]
    rows.extend(dict(id=k, split=Split.TRAIN) for k in ("same", "edge", "far"))
    points = {
        "val": [(0, 0), (10, 0), (10, 6), (0, 6)],
        "same": [(1, 0), (13, 0), (13, 20), (1, 20)],
        "edge": [(0, 0), (20, 0), (20, 13), (0, 13)],
        "far": [(0, 0), (20, 0), (20, 14), (0, 14)],
    }
    assert strict.exclude(rows, points, 0.05) == ["edge", "same"]
    assert strict.exclude(rows, points, 0.025) == ["same"]

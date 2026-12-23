import json

import pytest

from tools.hybrid.gf861.audit.exam import compare, plans


def test_exam_paths_and_overlap(tmp_path):
    with pytest.raises(ValueError, match="48"):
        plans(tmp_path)
    for i in range(48):
        path = tmp_path / "input/work/houses" / f"h{i + 1:02}" / "plan.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"pts": [[0, 0], [1, 0], [1, 2], [0, 2]]}))
    index = plans(tmp_path)
    with pytest.raises(ValueError, match="p01"):
        compare(index, [{"id": "p01", "plan": {"pts": [[0, 0], [4, 0], [4, 2], [0, 2]]}}])
    assert compare(index, [{"id": "p02", "plan": {"pts": [[0, 0], [3, 0], [3, 2], [0, 2]]}}])

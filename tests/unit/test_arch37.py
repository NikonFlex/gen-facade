import pytest

from tools.hybrid.fresh.arch37 import release


def test_paired_preserves_identity_and_reports_similarity():
    rows = [{"id": "h01", "outline": "bar", "pts": [[0, 0], [8, 0], [8, 6], [0, 6]]}]
    other = [dict(rows[0], pts=[[0, 0], [6, 0], [6, 8], [0, 8]])]
    result = release.paired([rows, other])
    assert result["size"]["paired"] == 0
    assert result["plan"]["shared"] == 1
    other[0]["pts"] = [[0, 0], [12, 0], [12, 9], [0, 9]]
    result = release.paired([rows, other])
    assert result["plan"]["shared"] == 0
    assert result["shape"]["paired"] == result["coarse"]["paired"] == 1
    other[0]["id"] = "h02"
    with pytest.raises(ValueError):
        release.paired([rows, other])

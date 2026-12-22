import pytest

from tools.hybrid.gf820.visual import count_changes


def test_window_has_independent_effect():
    case = dict(image="a", opening=0, job="caps", removed="b")
    data = dict(images={"a": "original"}, checks=[case])
    rows = count_changes(data, lambda a, b: {"pixels": 10 if a != b else 0})
    assert rows == [dict(image="a", opening=0, job="caps", pixels=10)]
    with pytest.raises(ValueError, match="Повтор"):
        count_changes(dict(data, checks=[case, case]), lambda a, b: {"pixels": 1})
    with pytest.raises(ValueError, match="не видна"):
        count_changes(data, lambda a, b: {"pixels": 0})

import pytest

from tools.hybrid.gf819 import compare


def result(s, a=80):
    return {"ok": True, "scores": {"plaster": {"s": s, "share": 1}}, "a": a}


def sample():
    actions = [
        dict(material="plaster", reduce=bool(i), edits=i + 1, x=[i], result=r)
        for i, r in enumerate([result(80), result(100, 70), result(75, 100)])
    ]
    return dict(base=result(80), actions=actions)


def test_permission_is_a_hard_mask_and_equal_score_keeps_source():
    doc = sample()
    assert len(compare.menu(doc, False)) == 1
    assert compare.choose(doc, "plaster", [0])["idx"] == -1
    assert compare.choose(doc, "plaster", [2, 1])["idx"] == 1
    doc["actions"][1]["result"] = {"ok": False, "reason": "ошибка"}
    assert compare.choose(doc, "plaster", [2, 1])["idx"] == -1


def test_features_are_identical_after_swapping_unseen_answers():
    doc = sample()
    x = compare.inputs(doc["actions"], "plaster")
    for action in doc["actions"]:
        del action["result"]
    assert compare.inputs(doc["actions"], "plaster") == x
    assert compare.inputs(doc["actions"], "wood") != x


def test_explicit_rejection_of_repeated_contours():
    with pytest.raises(ValueError):
        compare.unique([dict(key="a"), dict(key="a")])

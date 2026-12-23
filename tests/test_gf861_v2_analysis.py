import json

import pytest

from tools.hybrid.gf861.v2.analysis import results


def test_log_has_no_future_feedback(tmp_path):
    folder = tmp_path / "predictions"
    folder.mkdir()
    for i in [1, 2, 3]:
        (folder / f"q01-light-{i}.json").write_text(json.dumps({"prompt": str(i)}))
    trials = [
        {
            "round": 1 + i // 3,
            "slot": i + 1,
            "full": i in (0, 3, 7),
            "dsl": {"style": 1},
            "patch": None if i < 3 else {"base": 1, "changes": {"style": 1}},
            "program": {},
            "passport": {"slot": i + 1},
            "result": {"hash": str(i)},
        }
        for i in range(9)
    ]
    doc = {
        "id": "q01",
        "graph": {},
        "tasks": [{"method": "agent", "brief": "light", "trials": trials}],
    }
    rows = list(results.traces(tmp_path, doc, {"light": "Свет"}, "test_only"))
    assert [len(r["history"]) for r in rows] == [0, 3, 6]
    assert [r["prompt"] for r in rows] == ["1", "2", "3"]
    assert rows[-1]["history"][-1]["passport"]["slot"] == 6
    assert all(r["split"] == "test_only" for r in rows)
    with pytest.raises(ValueError):
        list(results.traces(tmp_path, doc, {"light": "Свет"}, "train"))


def test_patch_gains_count_eligibility_first():
    start = {"result": {"ok": True}, "eligible": True, "score": 0.5}
    failed = {"result": {"ok": True}, "eligible": False, "score": 1.0}
    assert results.rank(start) > results.rank(failed)
    assert results.rank(failed) > results.rank(
        {"result": {"ok": False}, "eligible": False, "score": 0}
    )


def test_sft_preserves_only_causal_context_and_matching_target():
    from tools.hybrid.gf861.v2.analysis import corpus

    row = {
        "house": "u01",
        "split": "train",
        "slot": 4,
        "round": 2,
        "prompt": 'GRAPH\nPAST\nReturn exactly {"patches":[...]}',
        "history": [{"dsl": {"style": 3}}, {}, {}],
        "dsl": {"style": 5},
        "patch": {"base": 1, "changes": {"style": 5}},
        "passport": {"future": "success"},
    }
    chat = corpus.dialogue(row)
    assert "PAST" in chat[0]["content"] and "future" not in chat[0]["content"]
    assert json.loads(chat[1]["content"]) == row["patch"]
    for fields in [{"split": "test_only"}, {"house": "q01"}, {"dsl": {"style": 8}}]:
        with pytest.raises(ValueError):
            corpus.dialogue(dict(row, **fields))

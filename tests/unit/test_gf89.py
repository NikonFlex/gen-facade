import pytest

from tools.hybrid.gf89 import learn


def test_local_constraint():
    note = dict(
        wall=1, openings=[1, 2], mode="gap", limitCm=50, length=5, shortCm=5, key="pier/1/1/2"
    )
    x = dict(coords=[[[1, 0.8, 2, 1], [2.45, 0.8, 2, 1]]])
    assert learn.shortage(x, note) == pytest.approx(5)
    x["coords"][0][1][3] = 0.8
    assert learn.shortage(x, note) == 0
    history = [(2, {}, {"notes": [note]})]
    assert learn.details(x, history)[0] == 1
    assert learn.details(x, history * 2) == learn.details(x, history)
    assert not any(learn.details({}, []))


def test_ratio_recomputed_at_new_width_and_both_edges():
    x = dict(coords=[[[4, 0.8, 2.8, 1.2]]])
    note = dict(wall=1, openings=[1], length=5, limitCm=52)
    assert learn.shortage(x, dict(note, mode="edge")) == pytest.approx(12)
    assert learn.shortage(x, dict(note, mode="tall", ratio=1.5)) == pytest.approx(20)
    assert learn.shortage(x, dict(note, mode="above", ceiling=3)) == pytest.approx(32)
    with pytest.raises(ValueError):
        learn.shortage(x, dict(note, mode="unknown"))


def test_filter_changes_only_the_affected_opening():
    from tools.hybrid.gf89 import compare

    note = dict(
        wall=1, openings=[1], mode="edge", length=5, limitCm=52, shortCm=2, key="corner/1/1"
    )
    menu = {1: dict(coords=[[[1, 0, 1, 1]]]), 2: dict(coords=[[[1, 0, 1, 0.8]]])}

    def first(base, options, target, history):
        return next(iter(options))

    choose = compare.filtered(first)
    assert choose({}, menu, 5, []) == 1
    assert choose({}, menu, 5, [(3, {}, {"notes": [note]})]) == 2
    assert len(menu) == 2


def test_verify_rejects_an_invented_answer():
    from tools.hybrid.gf89 import live

    row = dict(id="h01", base={"ok": True}, actions=[dict(code=1, result={"ok": False})])
    recorded = {"trace": [{"code": 1}], "pick": 0, "s": 0, "a": 90, "new": 0}
    actual = dict(
        house="h01",
        base=row["base"],
        answers={1: {"ok": False}},
        steps=[1],
        pick=0,
        s=0,
        a=90,
        new=0,
    )
    live.verify(actual, recorded, row)
    actual["answers"][1] = {"ok": True}
    with pytest.raises(ValueError):
        live.verify(actual, recorded, row)

"""Ночная проверка экспериментов gf#860."""
import pytest


def test_camera_center_and_rgb():
    from tools.hybrid.gf41.focus import project, timber
    assert project((0, 0, 0), (0, 0, 0), 10) == pytest.approx((380, 210))
    assert timber((156, 95, 55))
    assert not timber((216, 212, 200))


def test_diverse_not_duplicate():
    from tools.hybrid.gf41.ledger import diversity
    assert diversity([None, None]) == (0, 0)


def test_atomic_turns():
    from tools.hybrid.gf41.session import initial, step

    origin = initial()
    changed, status = step(origin, {"op": "set", "main": "brick"})
    assert status == "ok" and changed != origin
    assert step(changed, {"op": "ask"}) == (changed, "ask")
    assert step(changed, {"op": "undo"}) == (origin, "ok")
    for bad in ({"op": "set", "main": "wood"}, {"op": "set", "main": "brick", "x": 1},
                {"op": "set", "grid": []}, None, {"op": "swap", "anchor": "entry"}):
        state, reason = step(origin, bad)
        assert state == origin and reason != "ok"


def test_reachable_script():
    from tools.hybrid.gf41.script import SCENES, action
    from tools.hybrid.gf41.session import initial, step

    for scene in SCENES:
        current = initial()
        for _, command in scene:
            current, status = step(current, action(command))
            assert status in ("ok", "ask", "refuse")


def test_axis_pairing():
    from tools.hybrid.gf41.axes import pairing
    assert pairing([1., 1.04], [1.01, .96], .05) == {0: 1, 1: 0}
    assert pairing([1.], [1.051], .05) == {}


def test_repair_budget():
    from tools.hybrid.gf41.fix_actor import choose
    assert choose('{"id":2}', 4) == 2
    for bad in ['{"id":true}', '{"id":0}', '{"id":5}', '{"id":1,"drop":1}', '[]']:
        assert choose(bad, 4) is None


def test_command_language():
    from tools.hybrid.gf41.contrast import parse
    from tools.hybrid.gf41.session import initial, step
    assert parse("НАЗАД") == {"op": "undo"}
    assert parse("место=вход место=кухня") is None
    assert step(initial(), parse("отступ=45 рамки=сетка"))[1] == "ok"
    assert step(initial(), parse("отступ=13"))[0] == initial()


def test_stale_results_rejected():
    from tools.hybrid.gf41.replay import evaluate
    with pytest.raises(ValueError, match="неполная выгрузка"):
        evaluate("one", [[]])


def test_repair_uses_real_checks():
    from tools.hybrid.gf41.repair_report import score_choices
    row = dict(options=["fill", "clip"], scores={"clip": {"ok": True}, "fill": {"ok": False}})
    stats = score_choices(row, [{"id": 2}, {"id": 1}, {"id": 1}])
    assert stats["first"] and stats["any"] and not stats["last"]
    assert stats["accepted"] == "clip" and stats["repeated_failure"] == 1


def test_paired_metric_requires_both():
    from tools.hybrid.gf41.paired import joint
    yes, no = {"exact": True}, {"exact": False}
    assert joint([[yes, no, yes]], [[no, yes, yes]]) == [[False, False, True]]
    with pytest.raises(ValueError):
        joint([[yes]], [[no, yes]])


def test_adviser_has_no_actor_command():
    from tools.hybrid.gf41.advice import ADVISER
    assert "Не пиши JSON" in ADVISER
    assert "верни один JSON" not in ADVISER
    assert "Без пояснений" not in ADVISER
    assert "отменить последнюю" in ADVISER


def test_crossed_keeps_previous_only_when_visible():
    from tools.hybrid.gf41.crossed import visible
    from tools.hybrid.gf41.session import initial
    a = initial()
    b = [{"grid": "none"}, *a]
    assert visible("plain", a) == visible("plain", b)
    assert visible("rich", a) != visible("rich", b)


def test_scope_hidden_undo_drift():
    from tools.hybrid.gf41 import replay, scope_report, session

    scene = [("a", "main=brick"), ("b", "main=metal"), ("c", "ask"), ("d", "undo")]
    stack = session.initial()
    records = []
    for raw in ('{"op":"refuse"}', '{"op":"set","main":"metal"}', '{"op":"ask"}', '{"op":"undo"}'):
        stack, status = session.step(stack, session.read(raw))
        records.append(dict(history=[dict(raw=raw)], state=stack[-1], status=status))
    rows, = replay.evaluate("rich", [records], [scene])
    scope_report.trace(scene, rows, lambda _: dict(band=None, valid=True, preserved=True))
    summary = scope_report.summarize([rows])
    assert summary["hidden"] == 2
    assert summary["undo"] == [1, 0]
    assert summary["drift"] == 1


def test_recovery_keeps_unspecified_floor_and_duplicates(monkeypatch):
    from types import SimpleNamespace

    from tools.hybrid.gf41 import recovery

    one = SimpleNamespace(cls="door", floor=1, x_m=1., y_m=0., w_m=1., h_m=2.)
    unknown = SimpleNamespace(**{**vars(one), "floor": None})
    monkeypatch.setattr(recovery.repair, "positions", lambda sheet: sheet)
    result = recovery.openings({(0, "a"): one, (0, "b"): unknown, (0, "c"): unknown})
    assert sorted(result.values()) == [1, 2]


def test_recovery_invalid_tool_does_not_pass():
    from tools.hybrid.gf41.recovery import verify_action

    with pytest.raises(ValueError):
        verify_action({"key": "bad"}, [{"op": "lift", "ok": True}], {"feedback": {"lift": "error"}})


def test_combo_detects_one_cm_plan_change():
    from types import SimpleNamespace

    from tools.hybrid.gf41.combo import locks

    w = SimpleNamespace(id="o", cls="door", fixed=["x_m"], x_m=1., w_m=1.)
    face = SimpleNamespace(side=SimpleNamespace(index=0), elements=[w])
    sheet = SimpleNamespace(facades=[face])
    old = locks(sheet)
    w.x_m += .01
    assert locks(sheet) != old


def test_combo_order_preserves_candidate_identity():
    from tools.hybrid.gf41.combo_order import choose

    row = {"arms": {"base": {"pick": 2}, "hybrid": {"pick": 0, "stats": [1, 2, 3]}}}
    assert choose(row, "base") == 3
    assert choose(row, "hybrid") == 1


def test_gallery_control_counts_failed_trials():
    from tools.hybrid.gf41.control_view import summary

    clean = dict(window=[1, 2, 1], strict=[0, 2, 1], errors=[])
    bad = dict(clean, errors=["overlap"])
    row = dict(controls={"rule": clean},
               arms={"base": dict(stats=[clean, clean, bad], diversity=[2, 1])})
    assert summary([row], "base") == dict(window=[3, 6, 3], strict=[0, 6, 3],
                                          total=3, valid=2, unique=1)
    assert summary([row], "rule")["total"] == 1

"""Проверка изоляции Qwen от текстовых эвристик."""

import pytest

from genfacade import native_edit
from genfacade.models.step1_schema import Step1Response


def test_exam_is_frozen():
    from genfacade.train import native_corpus

    rows = native_corpus.exam()
    assert len(rows) == 500
    assert native_corpus.digest(rows) == native_corpus.EXAM_SHA
    with pytest.raises(ValueError):
        native_corpus.disjoint(rows, rows)


def test_native_frame_and_plan_lock(house, cfg):
    data = dict(side="N", floor=1, number=1, target="window")
    wider = Step1Response.model_validate({"action": dict(data, op="wider", amount_cm=10)})
    with pytest.raises(ValueError, match="план"):
        native_edit.execute(house, wider, cfg, None)
    paint = Step1Response.model_validate({"action": dict(data, op="paint", color="#174a86")})
    result = native_edit.execute(house, paint, cfg, None)
    assert result.changed and result.sheet != house
    assert not native_edit.execute(result.sheet, paint, cfg, None).changed


def test_training_counts_and_failures():
    from genfacade.train import native_data

    assert sum(native_data.QUOTAS.values()) == 10_000
    with pytest.raises(ValueError):
        native_data.prepare(501)


def test_score_detects_extra_change(cfg):
    from genfacade.train import native_corpus, native_score

    row = native_corpus.exam()[100]
    assert native_score.grade(row, row.response, cfg).exact
    bad = row.response.model_copy(update={"patch": row.response.patch.model_copy(
        update={"door_color": "#012345"})})
    result = native_score.grade(row, bad, cfg)
    assert result.target and not result.clean and not result.exact
    assert not native_score.grade(row, None, cfg).exact


def test_promotion_requires_full_evaluation():
    from genfacade.train.native_score import accepted

    totals = dict(first=100, single=100, double=100, address=50, complex=50, dialog=50,
                  relative=25, safety=25)
    scores = {key: dict(total=n, exact=n, clean=n, target=n) for key, n in totals.items()}
    assert accepted(scores, scores)
    assert not accepted(scores, {})
    assert not accepted(scores, dict(scores, first=dict(scores["first"], exact=99)))
    assert not accepted(scores, dict(scores, safety=dict(scores["safety"], exact=24)))
    assert not accepted(scores, dict(scores, address=dict(scores["address"], total=1)))


def test_infer_only_requires_adapter_and_valid_response(tmp_path, monkeypatch):
    from genfacade.models.step1_lora import Step1Predictor
    from genfacade.models.stub import ModelError

    predictor = Step1Predictor(tmp_path / "missing")
    with pytest.raises(ModelError):
        predictor.infer_only("Дом", None)
    predictor.adapter_dir = tmp_path
    monkeypatch.setattr(predictor, "_generate_raw", lambda *_: "not json")
    with pytest.raises(ModelError):
        predictor.infer_only("Дом", None)
    monkeypatch.setattr(predictor, "_generate_raw", lambda *_: '{"patch":{"floors":2}}')
    assert predictor.infer_only("Дом", None).patch.floors == 2

    def offline(*_):
        raise RuntimeError()

    monkeypatch.setattr(predictor, "_generate_raw", offline)
    with pytest.raises(ModelError):
        predictor.infer_only("Дом", None)


def test_dialog_after_rollback(tmp_path, house):
    from genfacade import revisions

    initial = revisions.initial(revisions.entry("Дом", "", []))
    (tmp_path / revisions.VERSIONS).mkdir()
    for i, parent in ((2, 1), (3, 2), (4, 1)):
        (tmp_path / revisions.snapshot(parent)).write_text(house.model_dump_json())
        initial["versions"].append(dict(version=i, parent=parent, prompt=f"Версия {i}"))
    for number, expected in ((3, ["Версия 2", "Версия 3"]), (4, ["Версия 4"])):
        initial["current"] = number
        revisions.write_json(tmp_path / revisions.HISTORY, initial)
        assert native_edit.context(tmp_path) == (expected, house)


def test_native_render_and_conflict(house, cfg):
    import json

    from genfacade.render.house3d import house_3d
    from genfacade.render.svg import sheet_svg

    target = dict(side="N", floor=1, number=1, target="window")
    paint = Step1Response.model_validate({"action": dict(target, op="paint", color="#174a86")})
    result = native_edit.execute(house, paint, cfg, None)
    assert "#174a86" in sheet_svg(result.sheet, cfg)
    assert "#174a86" in json.dumps(house_3d(result.sheet, cfg))
    invalid = Step1Response.model_validate({"action": dict(target, op="shutters_on"),
                                            "patch": {"floors": 3}})
    with pytest.raises(ValueError):
        native_edit.execute(house, invalid, cfg, None)
    ambiguous = Step1Response.model_validate({"action": dict(op="paint", target="window")})
    with pytest.raises(ValueError):
        native_edit.execute(house, ambiguous, cfg, None)
    unknown = Step1Response.model_validate({"patch": {"materials": {"main": {"kind": "bad"}}}})
    with pytest.raises(ValueError):
        native_edit.execute(house, unknown, cfg, None)


def test_native_sample_generator(tmp_path, cfg, monkeypatch):
    from genfacade.train import native_corpus, native_data
    from genfacade.train.step1_records import read_jsonl

    base = native_corpus.exam()
    safe = [r for r in base if r.mode is native_data.ModeKind.SAFETY]
    base = [r for r in base if r.mode is native_data.ModeKind.CREATE] + safe
    base = [native_data.replace(r, prompt="Приготовь " + r.prompt) for r in base]
    monkeypatch.setattr(native_data, "build_records", lambda *args, **kwargs: base)
    monkeypatch.setattr(native_data, "QUOTAS", dict.fromkeys(native_data.QUOTAS, 20))
    monkeypatch.setattr(native_data, "_cfg", lambda: cfg)
    native_data.save(tmp_path / "corpus", 500)
    rows = read_jsonl(tmp_path / "corpus/train.jsonl")
    assert len(rows) == 9
    assert {r.id.partition("-")[0] for r in rows} == set(native_data.QUOTAS)
    native_corpus.disjoint(rows, native_corpus.exam())


def test_native_metrics(tmp_path, cfg, monkeypatch):
    from genfacade.train import native_score

    all_rows = native_score.exam()
    sample = [all_rows[i] for i in (0, 40, 100, 152, 353, 391, 469, 499)]

    def answers(self, items, batch_size):
        return [(r.response.model_dump_json(exclude_none=True), 1.) for r in sample]

    monkeypatch.setattr(native_score.Step1Predictor, "generate_batch", answers)
    monkeypatch.setattr(native_score, "exam", lambda: sample)
    monkeypatch.setattr(native_score, "EXAM_SHA", native_score.digest(sample))
    report = native_score.evaluate(tmp_path, tmp_path / "measure", cfg)
    assert sum(row["exact"] for row in report.values()) == len(sample)
    legacy = native_score.evaluate(tmp_path, tmp_path / "legacy", cfg, True)
    assert legacy["safety"]["exact"] == 1


def test_reject_ignored_address(house, cfg):
    action = dict(op="darken", target="roof", number=1, side="N")
    with pytest.raises(ValueError):
        native_edit.execute(house, Step1Response.model_validate({"action": action}), cfg, None)


def test_pilot_cases(cfg):
    from genfacade.train import native_score
    from tools.native_studio import pilot_cases

    rows = pilot_cases()
    assert len(rows) >= 8
    for row in rows:
        assert native_score.grade(row, row.response, cfg).exact, row.id


def test_multi_window_training(cfg):
    from genfacade.train import native_data

    sheet = native_data.multi_window(1)
    target = dict(side="N", floor=1, number=2, target="window")
    paint = Step1Response.model_validate({"action": dict(target, op="paint", color="#174a86")})
    after = native_edit.execute(sheet, paint, cfg, None).sheet
    changed = [n for (_, e, n), (_, new, _) in zip(native_edit.openings(sheet),
               native_edit.openings(after), strict=True) if e != new]
    assert changed == [2]


def test_untrusted_reply_cannot_report_success(house, cfg):
    answer = Step1Response(reply="Сменил крышу и окна")
    result = native_edit.execute(house, answer, cfg, None)
    assert not result.changed and result.sheet == house
    assert "уточн" in result.reply.lower() and answer.reply not in result.reply


def test_native_actions_and_history(cfg):
    from genfacade.train import native_corpus

    before = native_corpus.example(1)
    patch = Step1Response.model_validate({"patch": {"materials": {"roof": {"kind": "ondulin"}}}})
    roof = native_edit.execute(before, patch, cfg, None).sheet
    restore = Step1Response.model_validate({"action": dict(op="restore_material", target="roof")})
    with pytest.raises(ValueError):
        native_edit.execute(roof, restore, cfg, None)
    restored = native_edit.execute(roof, restore, cfg, before)
    assert restored.sheet.spec.materials == before.spec.materials
    copy = Step1Response.model_validate({"action": dict(op="copy_color", target="door",
                                                         source="roof")})
    painted = native_edit.execute(before, copy, cfg, None).sheet
    assert painted.spec.door_color == native_edit.color(before, native_edit.Target.ROOF, cfg)
    window = dict(side="N", floor=1, number=1, target="window")
    wider = Step1Response.model_validate({"action": dict(window, op="wider", amount_cm=5)})
    assert native_edit.execute(before, wider, cfg, None).changed
    on = Step1Response.model_validate({"action": dict(window, op="shutters_on")})
    with_blinds = native_edit.execute(native_corpus.example(0), on, cfg, None).sheet
    tint = Step1Response.model_validate({"action": dict(window | {"target": "shutter"},
                                                       op="paint", color="#174a86")})
    assert native_edit.execute(with_blinds, tint, cfg, None).changed


def test_training_addresses_doors():
    import random

    from genfacade.train import native_data

    rng = random.Random("648-address")  # noqa: S311
    rows = (native_data._address(i, rng) for i in range(50))
    assert any(r.response.action.target is native_edit.Target.DOOR and native_data._valid(r)
               for r in rows)

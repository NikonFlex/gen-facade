"""gf#855 — data, обратимость параметров и различие между пропуском и сбросом."""

import json

from genfacade import edit, native_edit
from genfacade.datasets.synthetic import build
from genfacade.models.step1_schema import Step1Patch, Step1Response
from tools.hybrid.fresh.format33 import cases
from tools.hybrid.fresh.pilot33 import generate


def test_examples_match_response_schema_and_cover_all_fields():
    rows = cases.examples()
    assert rows == cases.examples()
    assert 12 <= len(rows) <= 20
    fields = set()
    for data in rows.values():
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False)
        answer = Step1Response.model_validate_json(raw)
        assert answer.model_dump(mode="json", exclude_none=True) == data
        fields.update(answer.patch.model_dump(exclude_none=True, exclude_defaults=True))
        assert answer.reply.strip()
    assert fields == set(Step1Patch.model_fields)
    assert rows["walls"]["wall_ops"] == [
        {"kind": "make_blind", "side": "N"},
        {"kind": "make_panoramic", "side": "S"},
    ]
    assert rows["copy"]["action"]["source"] == "roof"
    assert rows["porch_off"]["patch"]["porch_roof"]["enabled"] is False
    assert type(rows["flat"]["patch"]["roof_pitch_deg"]) is float


def test_clear_false_and_zero_are_not_omission():
    rows = cases.examples()
    payload = rows["clear"]["patch"]
    assert payload["gutters"] is False
    assert type(payload["chimneys"]) is int and payload["chimneys"] == 0
    assert "gutters" not in rows["covering"]["patch"]
    assert "chimneys" not in rows["covering"]["patch"]
    cfg = generate.profile()
    sheet = build.sample(44000, cfg).sheet
    before = edit.apply_edit(sheet, Step1Response.model_validate(rows["on"]), cfg).sheet
    assert before.spec.gutters and len(before.spec.chimneys) == 1
    other = edit.apply_edit(before, Step1Response.model_validate(rows["covering"]), cfg)
    assert other.changed and other.sheet.spec.gutters and len(other.sheet.spec.chimneys) == 1
    expected = before.model_copy(deep=True)
    expected.spec.gutters = False
    expected.spec.chimneys = []
    clear = Step1Response.model_validate(rows["clear"])
    for run in (edit.apply_edit, lambda s, r, c: native_edit.execute(s, r, c, None)):
        result = run(before, clear, cfg)
        assert result.changed and result.sheet == expected
        repeated = run(result.sheet, clear, cfg)
        assert not repeated.changed and repeated.sheet == expected


def test_refusal_keeps_entire_sheet():
    cfg = generate.profile()
    sheet = build.sample(44000, cfg).sheet
    answer = Step1Response.model_validate(cases.examples()["refusal"])
    assert answer.patch.is_empty() and not answer.wall_ops and answer.action is None
    assert answer.unsupported == ["бассейн"] and "бассейн" in answer.reply.lower()
    result = edit.apply_edit(sheet, answer, cfg)
    assert not result.changed and result.sheet == sheet
    assert result.unsupported == answer.unsupported and result.reply == answer.reply

"""gf#855 — data, пилот 3.3 для двух шагов и повтор выпуска."""

import json

import pytest

from genfacade import parts
from genfacade.datasets.synthetic import build
from genfacade.metrics import prompt
from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.schema import ElementClass, Source
from genfacade.train import step1_lora, step1_records
from tools.hybrid.fresh.pilot33 import text


@pytest.mark.parametrize("seed", [0, 2, 33020])
def test_claims_and_patch_match_finished_house(cfg, seed):
    sample = build.sample(seed, cfg)
    sheet = sample.sheet
    phrase, row = text.describe(sample, cfg)
    evaluation = prompt.evaluate(phrase, sheet, cfg)
    assert evaluation.score == evaluation.coverage == 1
    assert row["id"] == sample.id and row["mode"] == step1_records.ModeKind.CREATE
    messages = json.loads(json.dumps(row))["messages"]
    assert messages[1]["content"] == phrase
    answer = Step1Response.model_validate_json(messages[2]["content"])
    roof = sheet.roofs[parts.main_wing(sheet.wings)] if sheet.roofs else sheet.spec.roof
    assert answer.patch == Step1Patch(
        floors=sheet.spec.floors, style=sheet.spec.style, roof_kind=roof.kind,
    )
    count = sum(e.cls is ElementClass.WINDOW for f in sheet.facades for e in f.elements)
    assert [(r.claim.kind, r.claim.expected) for r in evaluation.results] == [
        (prompt.ClaimKind.FLOORS, sheet.spec.floors),
        (prompt.ClaimKind.ROOF, roof.kind),
        (prompt.ClaimKind.STYLE, sheet.spec.style),
        (prompt.ClaimKind.TOTAL_WINDOWS, count),
    ]
    assert "основной части" in phrase and "профиль" in phrase.lower()


def test_style_does_not_impose_material(cfg):
    sample = build.sample(0, cfg)
    sample.sheet.spec.style = "russian_timber"
    phrase, _ = text.describe(sample, cfg)
    claims = prompt.parse_claims(phrase, cfg.models.spec)
    assert [c.expected for c in claims if c.kind is prompt.ClaimKind.STYLE] == ["russian_timber"]
    assert not any(c.kind is prompt.ClaimKind.MATERIAL for c in claims)


def test_mixed_roof_cannot_be_substituted(cfg):
    sample = build.sample(2, cfg)
    sheet = sample.sheet
    main = parts.main_wing(sheet.wings)
    other = next(r for r in sheet.roofs if r.kind != sheet.spec.roof.kind)
    sheet.roofs[main] = other
    with pytest.raises(ValueError):
        text.describe(sample, cfg)


def test_inconsistent_floor_and_external_source_are_rejected(cfg):
    sample = build.sample(2, cfg)
    run = next(r for f in sample.sheet.facades for r in f.runs
               if r.part == parts.main_wing(sample.sheet.wings))
    run.floors += 1
    with pytest.raises(ValueError):
        text.describe(sample, cfg)
    foreign = build.sample(0, cfg)
    foreign.source = next(s for s in Source if s is not Source.SYNTHETIC)
    with pytest.raises(ValueError):
        text.describe(foreign, cfg)


def test_perfect_score_with_missing_claim_is_rejected(cfg, monkeypatch):
    sample = build.sample(0, cfg)
    partial = prompt.evaluate("Одноэтажный дом.", sample.sheet, cfg)
    assert partial.score == partial.coverage == 1
    monkeypatch.setattr(prompt, "evaluate", lambda *_: partial)
    with pytest.raises(ValueError):
        text.describe(sample, cfg)


def test_missing_svg_window_is_rejected(cfg, monkeypatch):
    parse = prompt.parse_sheet_svg

    def without_one_window(svg):
        sides = parse(svg)
        elements = next(es for es, _ in sides.values()
                        if any(e.cls is ElementClass.WINDOW for e in es))
        elements.remove(next(e for e in elements if e.cls is ElementClass.WINDOW))
        return sides

    monkeypatch.setattr(prompt, "parse_sheet_svg", without_one_window)
    with pytest.raises(ValueError, match="Лист не подтверждает"):
        text.describe(build.sample(0, cfg), cfg)


def test_jsonl_roundtrip_and_tampering(cfg, tmp_path):
    rows = [text.describe(build.sample(i, cfg), cfg)[1] for i in range(2)]
    path = tmp_path / "pilot.jsonl"

    def write(examples):
        path.write_text("".join(json.dumps(row) + "\n" for row in examples), encoding="utf-8")

    write(rows)
    assert text.verify(path, rows) == 2
    for changed in [rows[:1], rows[::-1], [rows[0], rows[0]]]:
        write(changed)
        with pytest.raises(ValueError):
            text.verify(path, rows)
    tampered = json.loads(json.dumps(rows))
    tampered[1]["messages"][2]["content"] = "{}"
    write(tampered)
    with pytest.raises(ValueError):
        text.verify(path, rows)
    write([rows[0], rows[0]])
    with pytest.raises(ValueError):
        text.verify(path, [rows[0], rows[0]])


def test_target_boundary_is_checked(cfg, tmp_path, monkeypatch):
    row = text.describe(build.sample(0, cfg), cfg)[1]
    path = tmp_path / "pilot.jsonl"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    prefix, target = step1_lora.split_prompt_and_target(row)
    monkeypatch.setattr(step1_lora, "split_prompt_and_target",
                        lambda _: (prefix + target[0], target[1:]))
    with pytest.raises(ValueError):
        text.verify(path, [row])

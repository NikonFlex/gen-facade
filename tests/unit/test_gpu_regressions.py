"""Контракты прогонов и оценки gf#640 без загрузки GPU-весов."""

import random
from pathlib import Path

import pytest
import shapely

from genfacade.metrics import realtest, step1_eval
from genfacade.models.step1_schema import MaterialPatch
from genfacade.plan import wings
from genfacade.schema import ElementClass, FixedField, Mode, PaletteRole, RoofKind
from genfacade.train import step1_corpus, step1_lora


def test_gpu_dependencies_and_manual_set():
    workflow = Path(".github/workflows/gpu.yml").read_text()
    upgrade = workflow.split('--upgrade "transformers>=4.51" peft bitsandbytes accelerate')[0]
    condition = upgrade.rsplit("if:", 1)[1]
    for job in ("train_step1", "eval_step1", "eval_ref", "step4_qlora_full",
                "step4_qlora_vs_gpt", "eval_prompt_visual", "smoke_studio_gpu"):
        assert job in condition
    for job in ("train_step1", "eval_step1"):
        step = workflow.split(f"if: inputs.job == '{job}'\n        run: |")[1]
        run = step.split("      - name:")[0]
        assert "tests/fixtures/step1_manual.jsonl" in run


def test_missing_adapter(tmp_path):
    with pytest.raises(FileNotFoundError):
        step1_lora.main(["--eval-only", str(tmp_path / "missing"), "--out", str(tmp_path)])


def test_create_palette():
    record = step1_corpus.read_jsonl(Path("tests/fixtures/step1_manual.jsonl"))[0]
    pred = record.response.model_copy(deep=True)
    patch = pred.patch.model_copy(update={
        "materials": {r: MaterialPatch(color="#223344") for r in PaletteRole},
        "accent_trim": "#222222", "environment": "scandi_snow"})
    pred = pred.model_copy(update={"patch": patch})

    def score():
        return step1_eval.evaluate_predictor("test", [record], lambda _: (pred, 0)).prompt_fidelity

    assert score() == 1
    patch = pred.patch.model_copy(update={"floors": 3})
    pred = pred.model_copy(update={"patch": patch})
    assert score() < 1


@pytest.mark.parametrize(("mode", "source"), [(Mode.BLIND, "sdxl"), (Mode.WITH_OPENINGS, "cnet")])
def test_vector_modes(tmp_path, cfg, mode, source):
    rows = realtest._vectorized({}, mode, {s: tmp_path for s in ("sdxl", "cnet")}, tmp_path, cfg)
    assert len(rows) == 2 and all(source in row.name for row in rows)


def test_no_hidden_claim(house, cfg):
    assert not realtest._prompts({"unknown": house}, {}, cfg)


def test_snap_only_first_floor(lay_out, cfg):
    sheet = lay_out(text="двухэтажный дом")
    facade = sheet.facades[0]
    low = next(e for e in facade.elements if e.cls is ElementClass.WINDOW and e.floor == 1)
    high = low.model_copy(update={"id": "upper", "floor": 2, "fixed": [],
                                  "y_m": low.y_m + sheet.spec.floor_heights_m[0]})
    facade.elements = [high, low.model_copy(update={"fixed": []})]
    result = realtest._snap_baseline(sheet, cfg)
    assert [e.floor for e in result.facades[0].elements if FixedField.X in e.fixed] == [1]


def test_axes_tolerance(cfg):
    rules = {g.id: g for g in cfg.guidelines.guideline}
    for key in ("window_vertical_axes", "facade_symmetry"):
        assert rules[key].params["tol_m"] == cfg.metrics.realism.axis_tol_m


def test_corpus_requests(cfg):
    records = step1_corpus.build_records(600, seed=42, prefix="train", cfg=cfg)
    commands = [s.rstrip(".") for row in step1_corpus.DATA["extra"] for s in row["text"]]
    for rec in records:
        if rec.mode is step1_corpus.ModeKind.CREATE:
            assert not any(", " + s in rec.prompt for s in commands)


def test_vivid_explicit_roof(cfg, monkeypatch):
    ctx = step1_corpus._GenContext(False, [], [], cfg, random.Random(42))  # noqa: S311
    monkeypatch.setitem(step1_corpus.DATA, "vivid", [step1_corpus.DATA["vivid"][1]])
    draft = step1_corpus._Draft(ctx, step1_corpus.LangKind.EN, 0)
    assert "flat roof" in draft.vivid(create=False)
    assert draft.patch["roof_kind"] == RoofKind.FLAT


def test_complex_wings_have_bounded_search(monkeypatch):
    shape = shapely.union_all([shapely.box(0, 0, 20, 2),
                               *(shapely.box(i, 2, i+1, 4) for i in range(1, 19, 2))])
    original = wings._cut
    calls = 0

    def counted(*args):
        nonlocal calls
        calls += 1
        assert calls <= wings.MAX_CANDIDATES
        return original(*args)

    monkeypatch.setattr(wings, "_cut", counted)
    pieces = wings.wings(list(shape.exterior.coords)[:-1])
    boxes = [shapely.box(r.x0_m, r.y0_m, r.x1_m, r.y1_m) for r in pieces]
    assert shapely.union_all(boxes).equals(shape)

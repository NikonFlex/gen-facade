"""Тесты генератора и валидатора корпуса шага 1 (gf#574)."""

import json
import random
from dataclasses import replace

import pytest
from factories import Step1ResponseFactory

from genfacade import color_harmony
from genfacade.edit import apply_edit
from genfacade.models.step1_schema import (
    MaterialPatch,
    Step1Patch,
    Step1Response,
    WallOp,
    WallOpKind,
)
from genfacade.schema import PaletteRole, RoofKind, WallDecorKind
from genfacade.train.step1_corpus import (
    ALL_MODES,
    ALL_ROOFS,
    ALL_WALL_OPS,
    SYSTEM_PROMPT,
    CorpusRecord,
    CorpusStats,
    LangKind,
    ModeKind,
    _maybe_add_human_noise,
    build_records,
    normalize_prompt,
    read_jsonl,
    validate_corpus,
    write_jsonl,
)


@pytest.mark.slow
def test_build_and_validate_corpus(cfg):
    train = build_records(240, seed=101, prefix="train", cfg=cfg)
    used = {(rec.mode, normalize_prompt(rec.prompt)) for rec in train}
    test = build_records(60, seed=202, prefix="test", cfg=cfg, exclude_prompts=used)

    assert len(train) == 240
    assert len(test) == 60
    assert train[0].id == "train-00001"
    assert test[0].id == "test-00001"

    stats = validate_corpus(train, test, cfg)
    assert isinstance(stats, CorpusStats)
    assert stats.train_count == 240
    assert stats.test_count == 60
    assert set(stats.styles) == set(cfg.styles.styles)
    assert set(stats.roofs) == {r.value for r in ALL_ROOFS}
    assert set(stats.wall_ops) == {op.value for op in ALL_WALL_OPS}
    assert set(stats.modes) == set(ALL_MODES)
    assert stats.modes["safety"] > 0
    assert set(stats.langs) == {"ru", "en"}
    assert set(stats.environments) == set(cfg.drawing.house3d.environments)
    assert stats.unsupported_records > 0

    for rec in (*train, *test):
        validated = Step1Response.model_validate(rec.response.model_dump())
        assert validated == rec.response
        if rec.mode == "safety":
            assert rec.response.patch.is_empty()
            assert not rec.response.wall_ops
            assert rec.response.reply.strip()


def test_chat_example_format_and_harmony(cfg):
    records = build_records(120, seed=303, prefix="sample", cfg=cfg)
    for rec in records:
        _assert_valid_chat_and_palette(rec)

    assert any(r.response.patch.porch_roof is not None for r in records)
    assert any(r.response.patch.wall_decor is not None for r in records)
    assert any(
        r.response.patch.shutters is False
        or r.response.patch.casing is False
        or r.response.patch.gutters is False
        for r in records
    )
    assert any(r.response.patch.vivid_palette is True for r in records)


def _assert_valid_chat_and_palette(rec: CorpusRecord) -> None:
    chat = rec.to_chat_example()
    assert chat["id"] == rec.id
    assert chat["mode"] == rec.mode
    assert chat["lang"] == rec.lang
    messages = chat["messages"]
    assert isinstance(messages, list)
    assert len(messages) == 3
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["role"] == "user"
    assert messages[2]["role"] == "assistant"
    assert Step1Response.model_validate_json(messages[2]["content"]) == rec.response

    patch = rec.response.patch
    if patch.materials and not patch.vivid_palette:
        palette = {r: mp.color for r, mp in patch.materials.items() if mp.color}
        if PaletteRole.MAIN in palette and len(palette) >= 2:
            assert color_harmony.score(palette, patch.style) >= color_harmony.MIN_SCORE


def test_jsonl_roundtrip(tmp_path, cfg):
    records = build_records(80, seed=404, prefix="rt", cfg=cfg)
    path = tmp_path / "nested" / "corpus.jsonl"
    write_jsonl(records, path)

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 80
    first_obj = json.loads(lines[0])
    assert {"id", "mode", "lang", "messages"} <= set(first_obj)

    loaded = read_jsonl(path)
    assert loaded == records


@pytest.mark.slow
def test_validate_detects_train_test_leakage(cfg):
    train = build_records(120, seed=501, prefix="tr", cfg=cfg)
    test = build_records(60, seed=502, prefix="te", cfg=cfg)
    leaked = replace(test[0], mode=train[0].mode, prompt=f"  {train[0].prompt.upper()}  ")
    if leaked.mode == "create":
        leaked = replace(leaked, state=None, response=train[0].response)
    else:
        leaked = replace(leaked, state=train[0].state, response=train[0].response)

    with pytest.raises(ValueError, match="Утечка между train и test"):
        validate_corpus(train, [leaked, *test[1:]], cfg)


def test_validate_rejects_broken_records(cfg):
    with pytest.raises(ValueError, match="Корпус пуст"):
        validate_corpus([], [], cfg)

    with pytest.raises(ValueError, match="count должен быть > 0"):
        build_records(0, seed=1, prefix="bad", cfg=cfg)

    train = build_records(120, seed=601, prefix="tr", cfg=cfg)
    test = build_records(60, seed=602, prefix="te", cfg=cfg)
    create_rec = next(r for r in train if r.mode == "create")
    edit_rec = next(r for r in train if r.mode == "edit")
    unsup_rec = next(r for r in train if r.mode == "unsupported")
    mixed_rec = next(r for r in train if r.mode == "mixed")
    safety_rec = next(r for r in train if r.mode == "safety")

    bad_cases = (
        replace(create_rec, prompt="   "),
        replace(create_rec, state={"style": "classic"}),
        replace(edit_rec, state=None),
        replace(unsup_rec, response=Step1ResponseFactory.build(
            patch=Step1Patch(style="classic"), unsupported=["балкон"], reply="x"
        )),
        replace(mixed_rec, response=Step1ResponseFactory.build(
            patch=Step1Patch(style="classic"), unsupported=[], reply="x"
        )),
        replace(safety_rec, response=Step1ResponseFactory.build(
            patch=Step1Patch(style="classic"), unsupported=["prompt_injection"], reply="x"
        )),
        replace(safety_rec, response=Step1ResponseFactory.build(
            unsupported=["offtopic"], reply="   ")),
        replace(create_rec, response=Step1ResponseFactory.build(
            patch=Step1Patch(style="unknown_style"), reply="x"
        )),
        replace(create_rec, response=Step1ResponseFactory.build(
            patch=Step1Patch(environment="unknown_env"), reply="x"
        )),
        replace(create_rec, response=Step1ResponseFactory.build(
            patch=Step1Patch(canopy="unknown_canopy"), reply="x"
        )),
        replace(create_rec, response=Step1ResponseFactory.build(
            patch=Step1Patch(materials={
                PaletteRole.MAIN: MaterialPatch(color="#ff00ff"),
                PaletteRole.ROOF: MaterialPatch(color="#fe01fe"),
            }),
            reply="x",
        )),
    )
    for bad in bad_cases:
        with pytest.raises(ValueError):
            validate_corpus([bad, *train[1:]], test, cfg)


def test_validate_rejects_incomplete_coverage(cfg):
    one = CorpusRecord(
        id="only-1",
        mode=ModeKind.CREATE,
        lang=LangKind.RU,
        state=None,
        prompt="Одноэтажный классический дом с плоской крышей.",
        response=Step1ResponseFactory.build(
            patch=Step1Patch(style="classic", floors=1, roof_kind=RoofKind.FLAT),
        ),
    )
    with pytest.raises(ValueError, match="Не покрыты"):
        validate_corpus([one], [], cfg)


def test_exclude_prompts_and_apply_edit_compat(house, cfg):
    train = build_records(80, seed=701, prefix="tr", cfg=cfg)
    excluded = {(r.mode, normalize_prompt(r.prompt)) for r in train}
    test = build_records(40, seed=701, prefix="te", cfg=cfg, exclude_prompts=excluded)
    assert all((r.mode, normalize_prompt(r.prompt)) not in excluded for r in test)

    for mode in ("edit", "unsupported", "mixed"):
        rec = next(r for r in train if r.mode == mode)
        res = apply_edit(house, rec.response, cfg, seed=1)
        if mode == "unsupported":
            assert not res.changed
            assert res.unsupported
        else:
            assert res.changed

    wall_rec = CorpusRecord(
        id="w-1",
        mode=ModeKind.EDIT,
        lang=LangKind.RU,
        state={"style": "classic"},
        prompt="Сделай северную стену глухой.",
        response=Step1ResponseFactory.build(
            wall_ops=[WallOp(kind=WallOpKind.MAKE_BLIND, side="N")],
        ),
    )
    assert apply_edit(house, wall_rec.response, cfg, seed=1).changed


@pytest.mark.slow
def test_safety_vague_and_human_noise_corpus(cfg):
    records = build_records(400, seed=808, prefix="hum", cfg=cfg)
    safety = [r for r in records if r.mode == "safety"]
    creates = [r for r in records if r.mode == "create"]
    edits = [r for r in records if r.mode == "edit"]

    assert len(safety) >= 18
    assert len(safety) <= 25
    assert len(edits) >= 150
    assert any(len(r.prompt.split()) <= 5 for r in edits)
    assert all(r.response.patch.is_empty() and not r.response.wall_ops for r in safety)
    unsup_tags = {tag for r in safety for tag in r.response.unsupported}
    assert {"prompt_injection", "offtopic", "empty_or_gibberish"} <= unsup_tags
    assert any(not r.response.unsupported for r in safety)

    assert any(len(r.prompt.split()) <= 6 for r in creates)
    assert any(
        "только не" in r.prompt.lower() or "just not" in r.prompt.lower()
        for r in creates
    )
    assert any(r.response.patch.roof_pitch_deg is not None for r in edits)
    assert any(r.response.patch.wall_decor is WallDecorKind.NONE for r in edits)
    assert any(
        r.response.patch.style is not None
        and r.response.patch.roof_kind is None
        and (
            "не трогай" in r.prompt.lower()
            or "не меняй" in r.prompt.lower()
            or "unchanged" in r.prompt.lower()
            or "roof" in r.prompt.lower()
        )
        for r in edits
    )

    rng = random.Random(7)  # noqa: S311
    noised = [
        _maybe_add_human_noise("Двухэтажный дом с террасой и мансардной крышей.", LangKind.RU, rng)
        for _ in range(80)
    ]
    assert any(
        "терас" in s or "двухэтаж " in s or "мансар" in s or s.startswith(
            ("короче, ", "слушай, ", "пжлст ", "ну типа ", "кстати, ")
        )
        for s in noised
    )


def test_stub_covers_unsupported_and_floors(cfg):
    from genfacade import edit
    from genfacade.train.step1_corpus import FLOOR_EN, FLOOR_RU, UNSUPPORTED_FEATURES

    for floors in (FLOOR_EN, FLOOR_RU):
        for count, phrases in floors.items():
            for phrase in phrases:
                assert edit.stub_edit(phrase, {}, cfg).patch.floors == count
    for label, ru, en in UNSUPPORTED_FEATURES:
        for phrase in (*ru, *en):
            response = edit.stub_edit(phrase, {}, cfg)
            assert response.unsupported == [label], phrase
            assert response.patch.is_empty(), phrase


def test_disjoint_prompt_templates(cfg):
    train = build_records(200, seed=42, prefix="train", cfg=cfg)
    test = build_records(200, seed=42, prefix="test", cfg=cfg)
    for mode in ModeKind:
        starts = [{tuple(r.prompt.split()[:2]) for r in rows if r.mode is mode}
                  for rows in (train, test)]
        assert all(starts) and starts[0].isdisjoint(starts[1])

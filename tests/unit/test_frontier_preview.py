"""Юнит-тесты смотровой матрицы 1 дома и веб-морды /frontier-preview (gf#749..756)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from genfacade import config, pipeline
from genfacade.schema import Element, ElementClass, FacadeSheet, Mode, PaletteRole
from genfacade.viewer.app import create_app
from tools import frontier_preview, frontier_preview_diag
from tools.frontier_calls import Stop


def test_strip_svg_windows_for_blind_removes_all_window_markers():
    cfg = config.load()
    raw = frontier_preview.E2E_PREVIEW_PLAN.read_text(encoding="utf-8")
    assert "#99ccff" in raw.lower()
    stripped = frontier_preview.strip_svg_windows_for_blind(raw)
    assert "#99ccff" not in stripped.lower()
    plan_blind = pipeline.preprocess(stripped, Mode.BLIND, cfg.plan)
    assert all(not side_openings for side_openings in [
        [o for o in plan_blind.openings if o.kind == "window"]
    ])


def test_feedback_prompt_contains_prev_reply_and_diagnostic():
    pr = frontier_preview._feedback_prompt("BASE", "BAD_REPLY", "window_outside_wall")
    assert "BASE" in pr
    assert "BAD_REPLY" in pr
    assert "window_outside_wall" in pr


def test_budget_estimate_structure():
    b = frontier_preview.estimate_budget(["codex", "gemini", "deepseek"], "codex")
    assert set(b) == {"codex", "gemini", "deepseek"}
    assert b["codex"]["e2e_max"] > 0 and b["codex"]["chain_max"] == 3
    assert b["gemini"]["e2e_max"] == 0 and b["deepseek"]["e2e_max"] == 0
    assert b["codex"]["total_max"] == 67
    assert b["gemini"]["total_max"] == 39


def test_frontier_preview_routes(tmp_path: Path, monkeypatch):
    cdir = tmp_path / "cells" / "step4__blind__demo"
    (cdir / "input").mkdir(parents=True)
    (cdir / "artifacts").mkdir(parents=True)
    meta = {
        "cell_id": "step4__blind__demo",
        "experiment": "step4",
        "row_label": "demo",
        "provider": "local-gpt",
        "model": "GPT",
        "mode": "blind",
        "format": "tokens",
        "status": "PASS",
        "attempts": 1,
        "seconds": 0.1,
        "metrics": {"has_svg": True, "has_3d": True, "has_sheet": True},
        "fairness_checks": {"val_only_not_test": True},
    }
    (cdir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    trace = [{"round": 1, "raw_reply": "OK"}]
    (cdir / "trace.json").write_text(json.dumps(trace), encoding="utf-8")
    (cdir / "input" / "prompt.txt").write_text("PROMPT_TEXT", encoding="utf-8")
    (cdir / "artifacts" / "eval.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    (cdir / "artifacts" / "sheet.svg").write_text("<svg></svg>", encoding="utf-8")
    (cdir / "artifacts" / "house3d.json").write_text(json.dumps({"meshes": []}), encoding="utf-8")
    (tmp_path / "manifest.json").write_text(
        json.dumps({"title": "demo", "cells": [meta]}), encoding="utf-8"
    )

    monkeypatch.setenv("GENFACADE_FRONTIER_PREVIEW_DIR", str(tmp_path))
    app = create_app(config.load())
    client = TestClient(app)

    assert client.get("/frontier-preview").status_code == 200
    idx = client.get("/api/frontier-preview/index")
    assert idx.status_code == 200 and idx.json()["title"] == "demo"
    cell = client.get("/api/frontier-preview/cell/step4__blind__demo")
    assert cell.status_code == 200 and cell.json()["input"]["prompt"] == "PROMPT_TEXT"
    assert client.get("/api/frontier-preview/cell/step4__blind__demo/svg").status_code == 200
    assert client.get("/api/frontier-preview/cell/step4__blind__demo/house3d").status_code == 200
    assert client.get("/api/frontier-preview/cell/..bad").status_code == 400


# ---------------------------------------------------------------------------
# gf#760..gf#765: автономные тесты без обращений к внешним LLM
# ---------------------------------------------------------------------------

def _sample_two_floor_sheet() -> tuple[FacadeSheet, FacadeSheet]:
    from genfacade.schema import BuildingType, HouseSpec, Material, Roof, RoofKind

    cfg = config.load()
    plan_svg = frontier_preview.E2E_PREVIEW_PLAN.read_text(encoding="utf-8")
    plan = pipeline.preprocess(plan_svg, Mode.WITH_OPENINGS, cfg.plan)
    spec = HouseSpec(
        building_type=list(BuildingType)[0],
        floors=2,
        floor_heights_m=[3.0, 3.0],
        plinth_m=0.5,
        eaves_m=6.5,
        roof=Roof(kind=RoofKind.FLAT),
        materials=[
            Material(id=PaletteRole.MAIN, kind="plaster", color="#ece6da"),
            Material(id=PaletteRole.PLINTH, kind="stone", color="#7a7a7a"),
            Material(id=PaletteRole.ROOF, kind="tile", color="#5a3a28"),
        ],
    )
    bare = pipeline.walls(spec, plan)
    return bare, bare.model_copy(deep=True)


def _win(eid: str, floor: int, y_m: float, material: PaletteRole | None = None) -> Element:
    return Element(
        id=eid,
        cls=ElementClass.WINDOW,
        x_m=1.0,
        y_m=y_m,
        w_m=1.2,
        h_m=1.4,
        floor=floor,
        material=material,
    )


def test_gf760_zero_windows_and_empty_floor_fail_facadebench():
    bare, empty_sheet = _sample_two_floor_sheet()
    # 0 окон -> проваливаются min_windows и window_floor_coverage.
    res0 = frontier_preview_diag.eval_facadebench(empty_sheet, bare, Mode.BLIND)
    assert res0["status"] == "FAIL"
    assert "min_windows" in res0["hard_failed"]
    assert "window_floor_coverage" in res0["hard_failed"]

    # Окна только на 1-м этаже при 2 этажах -> проваливается window_floor_coverage.
    only_f1 = empty_sheet.model_copy(deep=True)
    only_f1.facades[0].elements.append(_win("w1", 1, 1.4))
    res1 = frontier_preview_diag.eval_facadebench(only_f1, bare, Mode.BLIND)
    assert res1["status"] == "FAIL"
    assert "min_windows" not in res1["hard_failed"]
    assert "window_floor_coverage" in res1["hard_failed"]


def test_gf760_unknown_material_role_trim_excluded_from_usable():
    bare, sheet = _sample_two_floor_sheet()
    # Добавляем окна на оба этажа, чтобы геометрия прошла, но с несуществующей ролью trim.
    sheet.facades[0].elements.extend([
        _win("w1", 1, 1.4, PaletteRole.TRIM),
        _win("w2", 2, 4.4, PaletteRole.TRIM),
    ])
    # Убираем trim из spec.materials (как у Gemini JSON в blind).
    sheet.spec.materials = [m for m in sheet.spec.materials if m.id is not PaletteRole.TRIM]
    role_errs = frontier_preview_diag.check_material_roles(sheet)
    assert any("trim" in e for e in role_errs)
    outcome = frontier_preview_diag.classify_sheet_outcome(
        has_sheet=True,
        parse_error=None,
        schema_errors=role_errs,
        validator_errors=[],
        facadebench_status="PASS",
        svg_error="KeyError: 'trim'",
        house3d_error=None,
        has_svg=False,
        has_3d=True,
    )
    assert outcome["facadebench_status"] == "PASS"
    assert outcome["usable_sheet"] is False
    assert outcome["outcome_stage"] == "SCHEMA_ERROR"


def test_gf761_journal_recovery_deduplicates_shared_calls_and_excludes_obsolete(tmp_path: Path):
    import sqlite3

    db_path = tmp_path / "calls.sqlite"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE calls(provider TEXT, id TEXT, model TEXT, prompt TEXT, started REAL, "
        "seconds REAL, state TEXT, result TEXT, PRIMARY KEY(provider,id))"
    )
    rows = [
        ("codex", "prev-e2e-s1-codex", "gpt", "p", 1.0, 7.92, "ok", '{"text": "{}"}'),
        ("codex", "prev-e2e-blind-codex-codex-1", "gpt", "p", 2.0, 50.65, "ok", '{"text": "a"}'),
        ("codex", "prev-e2e-blind-codex-codex-2", "gpt", "p", 3.0, 48.22, "ok", '{"text": "b"}'),
        ("codex", "prev-e2e-blind-codex-codex-3", "gpt", "p", 4.0, 49.55, "ok", '{"text": "c"}'),
        ("codex", "prev-s4-st-54687-blind-tokens-r1", "gpt", "p", 5.0, 20.0, "ok", '{"text": "1"}'),
        (
            "codex",
            "prev-s4-st-54687-blind-tokens-fb-r2",
            "gpt",
            "p",
            6.0,
            15.0,
            "ok",
            '{"text": "2"}',
        ),
        (
            "codex",
            "prev-e2e-direct-svg-blind-codex",
            "gpt",
            "p",
            7.0,
            147.06,
            "ok",
            '{"text": "<svg/>"}',
        ),
        ("codex", "prev-obsolete-probe", "gpt", "p", 8.0, 99.0, "ok", '{"text": "old"}'),
    ]
    conn.executemany("INSERT INTO calls VALUES (?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()

    db_rows = frontier_preview_diag.load_journal_rows(db_path)
    t_e2e = frontier_preview_diag.build_cell_timing(
        cell_id="e2e__blind__codex-codex",
        experiment="e2e",
        provider="codex",
        mode="blind",
        fmt="pipeline",
        trace=[{"round": 1}],
        db_rows=db_rows,
    )
    assert t_e2e["attempts"] == 3
    assert t_e2e["stage_call_ids"] == [
        "prev-e2e-blind-codex-codex-1",
        "prev-e2e-blind-codex-codex-2",
        "prev-e2e-blind-codex-codex-3",
    ]
    assert abs(t_e2e["stage_seconds"] - 148.42) < 0.02
    assert abs(t_e2e["step1_seconds"] - 7.92) < 0.02

    t_svg = frontier_preview_diag.build_cell_timing(
        cell_id="e2e__blind__codex-direct-svg",
        experiment="e2e",
        provider="codex",
        mode="blind",
        fmt="direct_svg",
        trace=[{"round": 1}],
        db_rows=db_rows,
    )
    assert abs(t_svg["generation_seconds"] - 147.06) < 0.02

    # Общая 1-я попытка в двух ветках (#751 и #754) не должна считаться дважды.
    t_snap = frontier_preview_diag.build_cell_timing(
        cell_id="step4__blind__codex-tokens-snap1",
        experiment="step4",
        provider="codex",
        mode="blind",
        fmt="tokens",
        trace=[{"round": 1, "key": "prev-s4-st-54687-blind-tokens-r1"}],
        db_rows=db_rows,
    )
    t_fb = frontier_preview_diag.build_cell_timing(
        cell_id="step4__blind__codex-tokens-feedback",
        experiment="step4",
        provider="codex",
        mode="blind",
        fmt="tokens",
        trace=[
            {"round": 1, "key": "prev-s4-st-54687-blind-tokens-r1"},
            {"round": 2, "key": "prev-s4-st-54687-blind-tokens-fb-r2"},
        ],
        db_rows=db_rows,
    )
    cells = [
        {"cell_id": "e2e__blind__codex-codex", "provider": "codex", "timing": t_e2e},
        {"cell_id": "e2e__blind__codex-direct-svg", "provider": "codex", "timing": t_svg},
        {"cell_id": "step4__blind__codex-tokens-snap1", "provider": "codex", "timing": t_snap},
        {"cell_id": "step4__blind__codex-tokens-feedback", "provider": "codex", "timing": t_fb},
    ]
    acc = frontier_preview_diag.build_series_accounting(cells, db_rows)
    assert acc["unique_active_calls"] == 7
    assert len(acc["obsolete_calls"]) == 1
    assert acc["obsolete_calls"][0]["key"] == "prev-obsolete-probe"
    # Сумма без двойного учёта r1 (20.0) и без устаревшего (99.0):
    expected_total = round(7.92 + 50.65 + 48.22 + 49.55 + 20.0 + 15.0 + 147.06, 3)
    assert abs(acc["by_provider"]["codex"]["total_seconds"] - expected_total) < 0.01


def test_gf762_discretization_separates_grid_quantization_from_model_errors():
    cfg = config.load()
    bare, raw = _sample_two_floor_sheet()
    # Ставим точную дверь как в st-54687: x=2.72082, width=1.06467 -> 54 и 22 шага (2.70, 1.10).
    from genfacade.schema import OpeningKind

    door_op = next(o for o in bare.facades[0].side.openings if o.kind is OpeningKind.ENTRANCE)
    door_op.x_m = 2.72082
    door_op.width_m = 1.06467

    def _with_door(side_idx: int, x_m: float) -> FacadeSheet:
        copy = raw.model_copy(deep=True)
        copy.facades[side_idx].elements.append(
            Element(id="d1", cls=ElementClass.DOOR, x_m=x_m, y_m=0.0, w_m=1.10, h_m=2.10, floor=1)
        )
        return copy

    # 1. Модель точно повторила закодированную сетку (2.70, 1.10).
    raw_ok = _with_door(0, 2.70)
    res_ok = frontier_preview_diag.diagnose_discretization(bare, raw_ok, raw_ok, Mode.BLIND, cfg)
    assert res_ok["items"][0]["prompt_x_units"] == 54
    assert res_ok["items"][0]["prompt_width_units"] == 22
    assert res_ok["items"][0]["classification"] == "grid_quantization_only"
    assert res_ok["all_presnap_errors_explained_by_grid"] is True

    # 2. Контроль: сдвиг на лишний шаг сетки (+0.05 м) -> ошибка модели.
    raw_shift = _with_door(0, 2.75)
    res_shift = frontier_preview_diag.diagnose_discretization(
        bare, raw_shift, raw_shift, Mode.BLIND, cfg
    )
    assert res_shift["items"][0]["classification"] == "model_position_or_size_error"
    assert res_shift["all_presnap_errors_explained_by_grid"] is False

    # 3. Контроль: удаление двери -> missing_opening.
    res_del = frontier_preview_diag.diagnose_discretization(bare, raw, raw, Mode.BLIND, cfg)
    assert res_del["items"][0]["classification"] == "missing_opening"

    # 4. Контроль: перенос двери на другую стену -> missing_opening на стороне 0.
    raw_moved = _with_door(1, 2.70)
    res_moved = frontier_preview_diag.diagnose_discretization(
        bare, raw_moved, raw_moved, Mode.BLIND, cfg
    )
    assert res_moved["items"][0]["classification"] == "missing_opening"
    assert "сторонах [1]" in res_moved["items"][0].get("note", "")


def test_gf763_blind_svg_merges_segments_canonical_and_catches_old_recolor():
    cfg = config.load()
    raw = frontier_preview.E2E_PREVIEW_PLAN.read_text(encoding="utf-8")

    # Старая перекраска без слияния должна ловиться даже без #99ccff.
    old_recolored = raw.replace("#99ccff", "#000000")
    assert "#99ccff" not in old_recolored.lower()
    old_leak = frontier_preview_diag.check_blind_leak(None, "prompt", old_recolored)
    assert old_leak["svg_has_no_window_marker"] is True
    assert old_leak["svg_has_no_unmerged_window_splits"] is False

    # Новая очистка сливает сегменты и сохраняет контур, дверь и метры (12.18 м).
    clean = frontier_preview_diag.strip_svg_windows_for_blind(raw)
    clean_leak = frontier_preview_diag.check_blind_leak(None, "prompt", clean)
    assert clean_leak["svg_has_no_window_marker"] is True
    assert clean_leak["svg_has_no_unmerged_window_splits"] is True
    plan_clean = pipeline.preprocess(clean, Mode.BLIND, cfg.plan)
    plan_orig = pipeline.preprocess(raw, Mode.BLIND, cfg.plan)
    assert [round(s.length_m, 2) for s in plan_clean.sides] == [
        round(s.length_m, 2) for s in plan_orig.sides
    ]

    # Два плана с разными окнами дают байт-в-байт одинаковый blind SVG, но разные with_openings.
    # Сдвигаем окно на верхней стене: (260..420) -> (300..460), корректируя смежные стены.
    alt = (
        raw.replace(
            '<rect x="100" y="100" width="175" height="15" fill="#000000" />',
            '<rect x="100" y="100" width="215" height="15" fill="#000000" />',
        )
        .replace(
            '<rect x="260" y="100" width="160" height="15" fill="#99ccff" />',
            '<rect x="300" y="100" width="160" height="15" fill="#99ccff" />',
        )
        .replace(
            '<rect x="420" y="100" width="375" height="15" fill="#000000" />',
            '<rect x="460" y="100" width="335" height="15" fill="#000000" />',
        )
    )
    clean_raw = frontier_preview_diag.strip_svg_windows_for_blind(raw)
    clean_alt = frontier_preview_diag.strip_svg_windows_for_blind(alt)
    assert clean_raw == clean_alt
    p1 = pipeline.preprocess(raw, Mode.WITH_OPENINGS, cfg.plan)
    p2 = pipeline.preprocess(alt, Mode.WITH_OPENINGS, cfg.plan)
    assert [(o.x_m, o.width_m) for s in p1.sides for o in s.openings] != [
        (o.x_m, o.width_m) for s in p2.sides for o in s.openings
    ]

    # Непрямоугольный L-план: то же свойство (0 неслитых стыков, контур и метры сохранены).
    l_svg = Path("tests/fixtures/presets/05_L_classic_12x10.svg").read_text(encoding="utf-8")
    l_clean = frontier_preview_diag.strip_svg_windows_for_blind(l_svg)
    assert frontier_preview_diag.count_unmerged_wall_joins(l_clean) == 0
    p_l_clean = pipeline.preprocess(l_clean, Mode.BLIND, cfg.plan)
    p_l_orig = pipeline.preprocess(l_svg, Mode.BLIND, cfg.plan)
    assert [round(s.length_m, 2) for s in p_l_clean.sides] == [
        round(s.length_m, 2) for s in p_l_orig.sides
    ]


def test_gf764_schema_scale_guides_and_independent_plan_dimension_check():
    cfg = config.load()
    plan_svg = frontier_preview.E2E_PREVIEW_PLAN.read_text(encoding="utf-8")
    guide = frontier_preview_diag.facade_sheet_schema_guide()
    assert "regular" in guide and "casing" in guide and "#rrggbb" in guide
    scale = frontier_preview_diag.plan_scale_guide(plan_svg, Mode.WITH_OPENINGS, cfg)
    assert "0.90 м" in scale and "12.18 м" in scale

    # Оба одновызовных промпта (JSON и прямой SVG) содержат одинаковые правила масштаба.
    bare, sheet = _sample_two_floor_sheet()
    pr_json = frontier_preview._one_shot_json_prompt(plan_svg, "Дом", Mode.WITH_OPENINGS, bare, cfg)
    pr_svg = frontier_preview._one_shot_svg_prompt(plan_svg, "Дом", Mode.WITH_OPENINGS, cfg)
    assert scale in pr_json and scale in pr_svg

    # Все три класса ошибок схемы распознаются.
    err_classes = frontier_preview_diag.classify_format_errors(
        "Input should be 'regular' not 'standard'; "
        "ElementClass 'casing'; door_color pattern #3A2E28"
    )
    assert {"invalid_variant_enum", "invalid_element_class", "invalid_hex_color_case"}.issubset(
        set(err_classes)
    )

    # Подмена размеров (10.00 м вместо 12.18 м) ловится независимой проверкой по плану.
    shrunk = sheet.model_copy(deep=True)
    for f in shrunk.facades:
        f.side.length_m = 10.0
    ev = frontier_preview_diag.evaluate_against_plan(shrunk, plan_svg, Mode.WITH_OPENINGS, cfg)
    assert ev["dimensions_match"] is False
    assert len(ev["geometry_errors"]) == 4


def test_gf765_qwen_provider_strict_no_stub_fallback(tmp_path: Path, monkeypatch):
    # 1. Отсутствующий адаптер -> Stop до внешнего вызова.
    monkeypatch.delenv("GENFACADE_STEP1_ADAPTER", raising=False)
    try:
        frontier_preview_diag.QwenStep1Provider(pack_path=tmp_path / "missing.json")
        raise AssertionError("Ожидался Stop для отсутствующего пакета")
    except Stop:
        pass

    # 2. Несовместимое состояние перед правкой -> Stop.
    pack_file = tmp_path / "qwen.json"
    pack_file.write_text(
        json.dumps({
            "base_model": "Qwen3-4B-Instruct-2507",
            "adapter_sha256": "abc123",
            "cases": {
                "chain-t2": {
                    "text": "Поменяй стиль",
                    "state_before": {"floors": 1},
                    "raw_reply": "not-json",
                    "seconds": 1.2,
                },
                "chain-bad-json": {
                    "text": "Создай дом",
                    "state_before": None,
                    "raw_reply": "{broken json",
                    "seconds": 0.8,
                },
            },
        }),
        encoding="utf-8",
    )
    qp = frontier_preview_diag.QwenStep1Provider(pack_path=pack_file)
    try:
        qp.predict("chain-t2", "Поменяй стиль", {"floors": 2})
        raise AssertionError("Ожидался Stop при чужом состоянии в пакете")
    except Stop:
        pass

    # 3. Ошибка разбора в пакете -> честный отказ (parsed=None), без подмены stub_edit!
    pred = qp.predict("chain-bad-json", "Создай дом", None)
    assert pred.parsed is None
    assert pred.error is not None
    assert pred.source == "qwen_pack"
    assert pred.adapter_sha256 == "abc123"


def test_gf765_prepare_qwen_pack_runs_without_layout_checkpoint(tmp_path: Path, monkeypatch):
    cfg = config.load()
    plan_svg = frontier_preview.EDIT_CHAIN_PLAN.read_text(encoding="utf-8")

    class _FakeQwen:
        model_version = "Qwen3-4B-test"
        adapter_sha256 = "deadbeef"

        def predict(self, cid, text, state_before):
            from genfacade import edit

            ans = edit.stub_edit(text, state_before or {}, cfg)
            return frontier_preview_diag.Step1Prediction(
                parsed=ans,
                raw_reply=ans.model_dump_json(),
                raw_json=True,
                raw_schema=True,
                seconds=0.1,
                source="qwen_lora",
                model_version=self.model_version,
                adapter_sha256=self.adapter_sha256,
            )

    monkeypatch.setattr(
        frontier_preview_diag, "QwenStep1Provider", lambda **_kw: _FakeQwen()
    )
    out_file = tmp_path / "qwen.json"
    pack = frontier_preview_diag.prepare_qwen_pack(
        out_file,
        step1_cases=frontier_preview.STEP1_PREVIEW_CASES[:1],
        e2e_text=frontier_preview.E2E_PREVIEW_TEXT,
        edit_chain_turns=frontier_preview.EDIT_CHAIN_TURNS,
        edit_chain_plan_svg=plan_svg,
        cfg=cfg,
    )
    assert out_file.is_file()
    assert set(pack["cases"]) == {"val-s1-create", "e2e-create", "chain-t1", "chain-t2", "chain-t3"}
    assert pack["cases"]["chain-t2"]["state_before"] is not None
    assert pack["cases"]["chain-t3"]["state_before"] is not None

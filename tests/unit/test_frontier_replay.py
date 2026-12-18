"""Регрессии по результатам preview-1house-v2. Только локальные данные."""

import json

import pytest

from genfacade import config
from genfacade.schema import FacadeSheet, HouseTrim
from tools import frontier_preview, frontier_preview_diag
from tools.frontier_calls import Channel, State


def test_prompt_tracks_sheet_and_trim_fields():
    guide = frontier_preview_diag.facade_sheet_schema_guide()
    required = [name for name, field in FacadeSheet.model_fields.items() if field.is_required()]
    assert ", ".join(required) in guide and "version" not in guide
    assert ", ".join(HouseTrim.model_fields) in guide
    assert "spec.trim.*_color" not in guide and "cls='trim'" not in guide
    assert "spec.door_color" in guide and "spec.accent_trim" in guide
    assert "spec.trim.casing" in guide


def _timing(rows, *, slug="codex-codex", trace=None):
    return frontier_preview_diag.build_cell_timing(
        cell_id=f"e2e__blind__{slug}", experiment="e2e", mode="blind",
        fmt="pipeline", provider=Channel.CODEX, trace=trace or [{"round": 1}], db_rows=rows,
    )


def _rows(*keys):
    return {(Channel.CODEX, k): {"seconds": 2.0, "state": State.OK} for k in keys}


def test_blind_calls_use_only_latest_version_and_sort_rounds():
    s1 = "prev-e2e-s1-codex"
    old = "prev-e2e-blind-codex-codex-1"
    prefix = "prev-e2e-blind-v2-codex-codex-"
    keys = [prefix + str(i) for i in (1, 2)]
    rows = _rows(old, s1, *reversed(keys))
    timing = _timing(rows)
    assert timing["call_ids"] == [s1, *keys]
    assert timing["attempts"] == 2 and timing["stage_seconds"] == 4
    assert timing["all_calls_traceable"]
    assert _timing(_rows(old, s1))["stage_call_ids"] == [old]
    assert not _timing(_rows(s1))["all_calls_traceable"]
    assert not _timing(_rows(*keys))["all_calls_traceable"]
    assert not _timing(_rows(s1, keys[1]))["all_calls_traceable"]


def test_skipped_chain_turn_is_not_a_lost_request():
    def measure(state):
        return frontier_preview_diag.build_cell_timing(
            cell_id="edit_chain__t2__codex", experiment="edit_chain", mode="turn_2",
            fmt="chain", provider=Channel.CODEX, db_rows={},
            trace=[{"round": 2, "state_before": state, "seconds": 0.02, "error": "failed"}],
        )

    skipped = measure(None)
    assert skipped["attempts"] == 0 and skipped["generation_seconds"] == 0
    assert skipped["all_calls_traceable"] and not skipped["call_ids"]
    assert not measure({"floors": 2})["all_calls_traceable"]


def test_qwen_replay_uses_original_gpu_time(tmp_path):
    case = frontier_preview.STEP1_PREVIEW_CASES[0]
    entry = {"text": case["text"], "state_before": None, "raw_reply": "{}", "seconds": 39.253}
    pack = {"adapter_sha256": "abc", "cases": {case["id"]: entry}}
    path = tmp_path / "qwen.json"
    path.write_text(json.dumps(pack))
    cid = f"step1__{case['id']}__local"
    folder = tmp_path / "cells" / cid
    (folder / "input").mkdir(parents=True)
    (folder / "input/case.json").write_text(json.dumps(case))
    meta = dict(cell_id=cid, experiment="step1", provider="local", house_id=case["id"],
                step1_source="qwen_pack", step1_adapter_sha256="abc")
    (folder / "meta.json").write_text(json.dumps(meta))
    trace = [{"seconds": 0.001, "raw_reply": "{}"}]
    (folder / "trace.json").write_text(json.dumps(trace))
    cfg = config.load()
    result = frontier_preview.recompute_preview(tmp_path, cfg, qwen_pack=path)
    assert result["cells"][0]["seconds"] == entry["seconds"]
    assert frontier_preview.recompute_preview(tmp_path, cfg)["cells"][0]["seconds"] == 39.253
    entry["raw_reply"] = "different"
    path.write_text(json.dumps(pack))
    with pytest.raises(frontier_preview.Stop):
        frontier_preview.recompute_preview(tmp_path, cfg, qwen_pack=path)


def test_local_generation_seconds_survive_replay():
    timing = frontier_preview_diag.build_cell_timing(
        cell_id="e2e__blind__qwen-local", experiment="e2e", provider="local",
        mode="blind", fmt="pipeline", trace=[{"round": 1}], db_rows={}, local_seconds=18.41,
    )
    assert timing["generation_seconds"] == 18.41


def test_budget_includes_both_layout_pairs_in_each_mode():
    budget = frontier_preview.estimate_budget(["gemini"], None)
    # 4 раскладки + 3 текста + общий шаг 1 + 2 режима × 4 варианта + 3 правки.
    assert budget["gemini"]["typical_if_valid_first"] == 19
    assert budget["gemini"]["total_max"] == 67


def test_missing_stage_record_does_not_borrow_other_provider():
    key = "prev-s4-st-54687-blind-tokens-r1"
    rows = _rows(key)
    timing = frontier_preview_diag.build_cell_timing(
        cell_id="step4__blind__gemini-tokens-snap1", experiment="step4", mode="blind",
        fmt="tokens", provider=Channel.GEMINI, trace=[{"key": key}], db_rows=rows,
    )
    report = frontier_preview_diag.build_series_accounting(
        [{"provider": Channel.GEMINI, "timing": timing}], rows
    )
    assert not timing["all_calls_traceable"]
    assert report["unique_active_calls"] == 0


def test_packed_duration_is_not_cache_read_time(tmp_path, monkeypatch):
    case = frontier_preview.STEP1_PREVIEW_CASES[0]
    monkeypatch.setattr(frontier_preview, "STEP1_PREVIEW_CASES", [case])
    pack = {"adapter_sha256": "abc", "cases": {case["id"]: {
        "text": case["text"], "state_before": None, "raw_reply": "{}", "seconds": 9.25,
    }}}
    path = tmp_path / "qwen.json"
    path.write_text(json.dumps(pack))
    cells = []
    frontier_preview._run_step1(
        tmp_path, config.load(), [], None, cells,
        qwen_provider=frontier_preview_diag.QwenStep1Provider(pack_path=path),
    )
    assert cells[1]["seconds"] == 9.25
    assert cells[1]["timing"]["inference_seconds"] == 9.25

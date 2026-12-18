"""Автономные тесты многодомного пилота Шага 4 на manual/val (gf#749)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from genfacade import config
from genfacade.metrics import calibrate
from genfacade.schema import Source, Split
from tools import frontier_val_pilot
from tools.frontier_calls import Channel, Stop


def test_select_val_houses_accepts_default_val_and_blocks_test(monkeypatch):
    cfg = config.load()
    fake_val = {hid: object() for hid in frontier_val_pilot.VAL_PILOT_HOUSES}
    fake_test = {"st-test-001": object(), "st-test-002": object()}

    def _fake_houses(src, split, limit, _cfg):
        assert src is Source.MANUAL
        assert limit == 0
        return fake_val if split is Split.VAL else fake_test

    monkeypatch.setattr(calibrate, "houses", _fake_houses)
    selected = frontier_val_pilot.select_val_houses(frontier_val_pilot.VAL_PILOT_HOUSES, cfg)
    assert list(selected) == list(frontier_val_pilot.VAL_PILOT_HOUSES)
    assert len(selected) == 6

    with pytest.raises(Stop, match="manual/test"):
        frontier_val_pilot.select_val_houses(["st-test-001"], cfg)

    with pytest.raises(Stop, match="отсутствует в manual/val"):
        frontier_val_pilot.select_val_houses(["st-9999999"], cfg)

    # Пересечение val и test блокируется до выбора домов.
    monkeypatch.setattr(
        calibrate,
        "houses",
        lambda _s, sp, _l, _c: (
            {**fake_val, "st-overlap": object()}
            if sp is Split.VAL
            else {**fake_test, "st-overlap": object()}
        ),
    )
    with pytest.raises(Stop, match="изоляция сплитов"):
        frontier_val_pilot.select_val_houses(["st-54687"], cfg)


def test_estimate_val_budget_for_six_houses():
    budget = frontier_val_pilot.estimate_val_budget(
        frontier_val_pilot.VAL_PILOT_HOUSES,
        [Channel.CODEX, Channel.GEMINI, Channel.DEEPSEEK],
    )
    assert budget[Channel.CODEX]["typical_calls"] == 24
    assert budget[Channel.CODEX]["max_calls"] == 216
    assert budget[Channel.DEEPSEEK]["est_typical_usd"] is not None
    assert budget[Channel.CODEX]["est_typical_usd"] is None


def test_rekey_house_cells_separates_houses(tmp_path: Path):
    for hid in ("st-54687", "st-39522"):
        cid = "step4__blind__codex-json-snap1"
        cdir = tmp_path / "cells" / cid
        cdir.mkdir(parents=True)
        meta = {"cell_id": cid, "row_label": "codex (json)", "house_id": hid}
        (cdir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        moved = frontier_val_pilot._rekey_house_cells(tmp_path, hid, [meta])
        assert moved[0]["cell_id"] == f"step4__{hid}__blind__codex-json-snap1"
        assert (tmp_path / "cells" / moved[0]["cell_id"] / "meta.json").is_file()
    assert (tmp_path / "cells" / "step4__st-54687__blind__codex-json-snap1" / "meta.json").is_file()
    assert (tmp_path / "cells" / "step4__st-39522__blind__codex-json-snap1" / "meta.json").is_file()

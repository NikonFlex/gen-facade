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


def test_select_val_houses_accepts_default_val_and_blocks_test():
    cfg = config.load()
    selected = frontier_val_pilot.select_val_houses(frontier_val_pilot.VAL_PILOT_HOUSES, cfg)
    assert list(selected) == list(frontier_val_pilot.VAL_PILOT_HOUSES)
    assert len(selected) == 6

    test_houses = calibrate.houses(Source.MANUAL, Split.TEST, 0, cfg)
    sample_test_id = next(iter(sorted(test_houses)))
    with pytest.raises(Stop, match="manual/test"):
        frontier_val_pilot.select_val_houses([sample_test_id], cfg)

    with pytest.raises(Stop, match="отсутствует в manual/val"):
        frontier_val_pilot.select_val_houses(["st-9999999"], cfg)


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

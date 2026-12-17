"""Два плеча получают одинаковые дома, режимы и число шагов."""

import pytest

from genfacade.schema import Mode, Split
from tools import dev_pair


def test_same_seed_and_budget(cfg):
    rows = dev_pair.pair(850000, (cfg, cfg))
    assert rows and rows[0] == rows[1]
    assert {r.mode for r in rows[0]} == set(Mode)
    assert all(r.split in (Split.TRAIN, Split.VAL) for r in rows[0])


def test_runner_guard(monkeypatch):
    monkeypatch.setenv("RUNNER_NAME", "other")
    with pytest.raises(RuntimeError, match="home-3060"):
        dev_pair.require_home()

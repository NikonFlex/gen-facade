"""Unit tests for GF8.3 agents verifier (no torch, synthetic data only)."""

import json
from pathlib import Path

import pytest

from tools.hybrid.gf83 import agents, verify_agents


def _make_house(key: str) -> dict:
    labels = [label for label, _ in agents.MENUS[key]]
    trials = [
        {
            "label": label,
            "ok": True,
            "s": 50.0 + idx * 5,
            "a": 80.0,
            "reason": "",
            "hash": f"{key}-{idx}",
            "facts": {"belt": True, "contrast": True},
            "evidence": {"flow": None},
        }
        for idx, label in enumerate(labels)
    ]
    return {
        "id": key,
        "project": {"input": {"roof": "hip" if key == "471-h07" else "shed", "finish": "base"}},
        "trials": trials,
    }


def _make_fixture(tmp_path: Path) -> Path:
    root = tmp_path / "gf83"
    (root / "rows").mkdir(parents=True)
    (root / "local").mkdir(parents=True)
    traces = {}
    for key in agents.MENUS:
        house = _make_house(key)
        (root / "rows" / f"{key}.json").write_text(json.dumps(house, ensure_ascii=False))
        # local/ may contain extra recoloring trials outside the 6 menu items.
        local_house = json.loads(json.dumps(house))
        local_house["trials"].append(
            {
                "label": "Оттенок дерева 1",
                "ok": True,
                "s": 100.0,
                "a": 100.0,
                "reason": "",
                "hash": f"{key}-extra",
                "facts": {"belt": True, "contrast": True},
                "evidence": {"flow": None},
            }
        )
        (root / "local" / f"{key}.json").write_text(json.dumps(local_house, ensure_ascii=False))
        menu = agents.menu_for(key, house)
        house_trace = {"rules": [agents.play(house, menu, i, "Правила") for i in agents.POLICY]}
        for name, roles in (("solo", agents.SOLO), ("team", agents.TEAM)):
            run = []
            for step_idx in range(len(roles)):
                used = [r["action"] for r in run]
                p = agents.prompt(house, menu, run, roles[step_idx])
                chosen = next(i for i in range(1, len(menu) + 1) if i not in used)
                logits = [-5.0] * 10
                logits[chosen] = 5.0
                play_res = agents.play(house, menu, chosen, roles[step_idx])
                run.append({**play_res, "prompt": p, "logits": logits, "tokens": 64})
            house_trace[name] = run
        traces[key] = house_trace
    payload = {"timings": {"load": 1.0, "rounds": [1.0] * 4}, "traces": traces}
    (root / "agents.json").write_text(json.dumps(payload, ensure_ascii=False))
    return root


def test_verify_all_passes_clean_fixture(tmp_path: Path) -> None:
    root = _make_fixture(tmp_path)
    summary = verify_agents.verify_all(root)
    assert summary["decisions"] == 24
    assert summary["houses"] == 3
    assert summary["ok"] is True


def test_verify_all_rejects_bad_tokens_and_local_mismatch(tmp_path: Path) -> None:
    root = _make_fixture(tmp_path)
    data = json.loads((root / "agents.json").read_text())
    data["traces"]["471-h07"]["solo"][0]["tokens"] = True
    (root / "agents.json").write_text(json.dumps(data, ensure_ascii=False))
    with pytest.raises(ValueError, match="tokens"):
        verify_agents.verify_all(root)

    root2 = _make_fixture(tmp_path / "m2")
    local_p = root2 / "local" / "471-h07.json"
    local_data = json.loads(local_p.read_text())
    local_data["trials"][0]["hash"] = "TAMPERED"
    local_p.write_text(json.dumps(local_data, ensure_ascii=False))
    with pytest.raises(ValueError, match="local"):
        verify_agents.verify_all(root2)

"""Проверка кодогенерации контрактов, чистого контура и матрицы переходов."""

from __future__ import annotations

import ast
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_codegen_is_reproducible_and_check_passes():
    from research_memory import codegen

    first = codegen.render_all()
    second = codegen.render_all()
    assert first == second
    assert len(first) >= 6
    assert codegen.check_generated() == []


def test_codegen_detects_manual_drift(tmp_path):
    from research_memory import codegen

    out_dir = tmp_path / "generated"
    codegen.write_all(out_dir=out_dir)
    assert codegen.check_generated(out_dir=out_dir) == []
    victim = out_dir / "enums.py"
    victim.write_text(victim.read_text(encoding="utf-8") + "\n# drift\n", encoding="utf-8")
    drifted = codegen.check_generated(out_dir=out_dir)
    assert drifted and "enums.py" in drifted[0]


def test_refusal_codes_have_russian_messages_and_enum_backed_sql():
    from research_memory.generated.enums import RecordKind, RefusalCode, RunState, Verdict
    from research_memory.generated.prompts import REFUSAL_MESSAGES
    from research_memory.generated.schema_sql import SCHEMA_SQL

    assert set(REFUSAL_MESSAGES.keys()) == set(RefusalCode)
    for msg in REFUSAL_MESSAGES.values():
        assert isinstance(msg, str) and len(msg.strip()) >= 5

    for state in RunState:
        assert f"'{state.value}'" in SCHEMA_SQL
    for kind in RecordKind:
        assert f"'{kind.value}'" in SCHEMA_SQL
    for verdict in Verdict:
        assert f"'{verdict.value}'" in SCHEMA_SQL

    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA_SQL)
    conn.execute("PRAGMA foreign_keys = ON;")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO runs (run_id, protocol_hash, question, method, code_revision,"
            " dataset_split, weights, settings_json, metrics_json, budget_json, seed,"
            " state, executor, created_at, updated_at)"
            " VALUES ('r1','h1','q','m','rev','s','w','{}','{}','{}',0,'bogus','e','t','t')"
        )
    conn.close()


def test_state_machine_all_pairs_match_declared_table(tmp_path):
    from research_memory.generated.enums import ActorRole, RefusalCode, RunState
    from research_memory.generated.transitions import RUN_TRANSITIONS
    from research_memory.state import MemoryRefusal, advance_run
    from research_memory.store import MemoryStore

    store = MemoryStore(tmp_path / "rm.sqlite3")
    store.initialize()

    # Check every pair (src, dst) directly through the single writer `advance_run`
    for src in RunState:
        allowed_dsts = {edge.to_state for edge in RUN_TRANSITIONS if edge.from_state is src}
        for dst in RunState:
            run_id = f"pair-{src.value}-{dst.value}"
            with store.transaction() as conn:
                conn.execute(
                    "INSERT INTO runs (run_id, protocol_hash, question, method, code_revision,"
                    " dataset_split, weights, settings_json, metrics_json, budget_json, seed,"
                    " state, executor, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        run_id,
                        f"hash-{run_id}",
                        "q",
                        "m",
                        "rev",
                        "val",
                        "none",
                        "{}",
                        "[]",
                        "{}",
                        0,
                        src.value,
                        "exec-a",
                        "2026-12-29T00:00:00Z",
                        "2026-12-29T00:00:00Z",
                    ),
                )
            if dst in allowed_dsts:
                payload = (
                    {
                        "result": {
                            "executor": "exec-a",
                            "measurements": {"score": 1.0},
                            "conclusion": "done",
                            "limitations": ["none"],
                            "dead_ends": [],
                            "next_question": "next",
                        }
                    }
                    if dst is RunState.COMPLETED
                    else {"reason": "expected test transition"}
                )
                updated = advance_run(
                    store=store,
                    run_id=run_id,
                    to_state=dst,
                    actor=ActorRole.EXECUTOR,
                    payload=payload,
                )
                assert updated.state is dst
            else:
                with pytest.raises(MemoryRefusal) as exc_info:
                    bad_payload = (
                        {
                            "result": {
                                "executor": "other",
                                "measurements": {"score": -999.0},
                                "conclusion": "conflict",
                                "limitations": ["none"],
                                "dead_ends": [],
                                "next_question": "none",
                            }
                        }
                        if dst is RunState.COMPLETED
                        else {"reason": "invalid transition check"}
                    )
                    advance_run(
                        store=store,
                        run_id=run_id,
                        to_state=dst,
                        actor=ActorRole.EXECUTOR,
                        payload=bad_payload,
                    )
                assert exc_info.value.code is RefusalCode.INVALID_TRANSITION


def _assert_no_imports(
    pkg_dir: Path, forbidden: set[str], allowed: set[str] | None = None
) -> None:
    skip = allowed or set()
    for path in sorted(pkg_dir.rglob("*.py")):
        if path.name in skip:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden, (
                        f"{path}:{node.lineno} imports {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden, (
                    f"{path}:{node.lineno} imports from {node.module}"
                )
            elif allowed and isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr not in {"execute", "executescript"}, (
                    f"{path}:{node.lineno} calls .{node.func.attr}()"
                )


def test_research_memory_has_no_forbidden_imports():
    pkg_dir = ROOT / "research_memory"
    assert pkg_dir.is_dir()
    _assert_no_imports(pkg_dir, {"genfacade", "lume", "tests", "tools"})


def test_sqlite3_stays_inside_storage_layer():
    _assert_no_imports(
        ROOT / "research_memory",
        {"sqlite3"},
        {
            "store.py",
            "repository.py",
            "history_repository.py",
            "consolidate_repository.py",
            "verification_repository.py",
        },
    )


def test_single_schema_generates_models_and_mcp_and_detects_type_drift(tmp_path):
    import json

    from pydantic import ValidationError

    from research_memory import codegen
    from research_memory.generated.payload_models import ProtocolPayload, ResultPayload

    raw_contract = json.loads((ROOT / "research_memory" / "contract.json").read_text("utf-8"))
    assert "protocol_fields" not in raw_contract
    assert "required_result_fields" not in raw_contract

    with pytest.raises(ValidationError):
        ProtocolPayload.model_validate({
            "seed": "not-an-int",
            "budget": {"runs": 2},
            "metrics": ["fgw"],
            "settings": {"t": 0.5},
            "weights": "w-test",
            "dataset_split": "val-48",
            "code_revision": "abc12345",
            "method": "method-x",
            "question": "test question?",
        })
    with pytest.raises(ValidationError):
        ResultPayload.model_validate({
            "executor": "e", "measurements": "not-a-dict", "conclusion": "c",
            "limitations": [], "dead_ends": [], "next_question": "nq",
        })

    mutated = json.loads(json.dumps(raw_contract))
    mutated["schemas"]["Protocol"]["properties"]["seed"]["type"] = "string"
    mutated_path = tmp_path / "contract.json"
    mutated_path.write_text(json.dumps(mutated), encoding="utf-8")
    out_dir = tmp_path / "generated"
    codegen.write_all(out_dir=out_dir, contract_path=mutated_path)
    drift = codegen.check_generated(out_dir=out_dir)
    assert "drift: payload_models.py" in drift
    assert "drift: mcp_tools.py" in drift

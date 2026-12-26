"""Красные тесты gf#872: clean_contour_jev --strict, lume_ast_guards и jev_receipt_gate."""

from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tools import clean_contour_jev

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/clean_contour_jev.py"
SKILL_FILE = ROOT / ".agents/skills/clean-contour-check/SKILL.md"
GIT = shutil.which("git") or "/usr/bin/git"
EXPECTED_CARDS = {f"C{idx}" for idx in (*range(1, 19), *range(20, 28), 29)}
HEAD_SHA = "a" * 40
OTHER_SHA = "b" * 40
DIGEST = "c" * 64
REVIEWER = "GPT-6.3-Astra High"
VALID_REASON = "Подтверждено чтением модуля и вызовов: нарушения нет."

MOCK_STRICT = """#!/usr/bin/env python3
import base64, json, os, sys, time
prompt = base64.b64decode(sys.stdin.read().strip()).decode("utf-8")
card = prompt.split("## ", 1)[1].split(".", 1)[0]
mode = os.environ.get("MOCK_MODE", "clean")
if mode == "timeout":
    time.sleep(3)
if mode == "error":
    sys.exit(3)
if mode == "bad_json":
    print("not-json")
    sys.exit(0)
table = {
    "clean": {"verdict": "clean", "p_dirty": 0.04, "p_clean": 0.90, "p_unclear": 0.06},
    "low_clean": {"verdict": "clean", "p_dirty": 0.10, "p_clean": 0.8499, "p_unclear": 0.0501},
    "dirty": {"verdict": "dirty", "p_dirty": 0.92, "p_clean": 0.03, "p_unclear": 0.05},
    "unclear": {"verdict": "unclear", "p_dirty": 0.30, "p_clean": 0.30, "p_unclear": 0.40},
    "mixed": (
        {"verdict": "clean", "p_dirty": 0.02, "p_clean": 0.94, "p_unclear": 0.04}
        if card == "C4"
        else {"verdict": "dirty", "p_dirty": 0.91, "p_clean": 0.04, "p_unclear": 0.05}
    ),
}
print(json.dumps(table[mode]))
"""

NEW_CARD_SNIPPETS: tuple[tuple[str, str], ...] = (
    ("C16", 'def mark_paid(order):\n    if order.status == "ok":\n        order.status = "paid"\n'),
    ("C17", 'const canCancel = order.status === "submitted";\n'),
    ("C18", 'db.execute("UPDATE runs SET state = 1 WHERE id = ?", (run_id,))\n'),
    ("C20", 'value = payload.get("key", "default")\n'),
    ("C21", 'def resolve_job_state(payload):\n    return payload.get("audio_path")\n'),
    ("C22", "done = subprocess.run(cmd)\n"),
    ("C23", '@event.listens_for(Order, "after_insert")\ndef f(m, c, t):\n    c.execute("x")\n'),
    ("C24", "asyncio.create_task(send_receipt(order))\n"),
    ("C25", "ts = datetime.now()\nval = random.random()\n"),
    ("C26", 'flag = os.environ.get("X")\n'),
    ("C27", 'except Exception as exc:\n    raise HTTPException(422, detail={"code": "err"})\n'),
    ("C29", 'assert_transition(TABLE, "a", "b")\nre.search(r"time\\.time\\(", "time.time()")\n'),
)

GUARD_CASES: tuple[tuple[str, str, str], ...] = (
    ("LUME_RAW_GET", "domain/parse.py", 'def f(raw):\n    return raw.get("k", "fallback")\n'),
    ("LUME_RAW_GET", "domain/parse_one.py", 'def f(raw):\n    return raw.get("k")\n'),
    ("LUME_GLOBAL_RANDOM", "domain/r1.py", "import random\nX = random.random()\n"),
    ("LUME_GLOBAL_RANDOM", "domain/r2.py", "from random import randint\nX = randint(1, 3)\n"),
    ("LUME_GLOBAL_RANDOM", "domain/r3.py", "import numpy\nX = numpy.random.rand()\n"),
    ("LUME_GLOBAL_RANDOM", "domain/r4.py", "import numpy\nnp = numpy\nX = np.random.choice([1])\n"),
    ("LUME_WALL_CLOCK", "domain/t1.py", "from datetime import datetime\nT = datetime.now()\n"),
    ("LUME_WALL_CLOCK", "domain/t2.py", "from datetime import datetime\nT = datetime.utcnow()\n"),
    ("LUME_WALL_CLOCK", "domain/t3.py", "import time\nT = time.time()\n"),
    ("LUME_RAW_ENV", "domain/e1.py", 'import os\nV = os.environ["MODE"]\n'),
    ("LUME_RAW_ENV", "domain/e2.py", 'import os\nV = os.getenv("MODE")\n'),
    ("LUME_LEGACY_IMPORT", "domain/l1.py", "import genfacade\n"),
    ("LUME_LEGACY_IMPORT", "domain/l2.py", 'NAME = "genfacade"\n'),
    ("LUME_LEGACY_IMPORT", "domain/l3.py", "genfacade_flag = True\n"),
)

DOMAIN_TERMS: tuple[str, ...] = (
    "facade",
    "window",
    "door",
    "roof",
    "plinth",
    "cornice",
    "attic",
    "gable",
    "shutter",
    "chimney",
)

RECEIPT_EDITS: dict[str, tuple[str, str, object]] = {
    "stale_revision": ("acceptance", "revision", OTHER_SHA),
    "short_revision": ("acceptance", "revision", "deadbeef"),
    "broken_plan_parent": ("plan", "parentReviewId", "99999999-9999-9999-9999-999999999999"),
    "broken_acceptance_parent": (
        "acceptance", "parentReviewId", "88888888-8888-8888-8888-888888888888",
    ),
    "wrong_req_stage": ("requirements", "stage", "plan"),
    "wrong_plan_stage": ("plan", "stage", "acceptance"),
    "wrong_acc_stage": ("acceptance", "stage", "requirements"),
    "req_inconclusive": ("requirements", "status", "inconclusive"),
    "plan_failed": ("plan", "status", "failed"),
    "acc_inconclusive": ("acceptance", "status", "inconclusive"),
    "empty_decisions": ("acceptance", "decisions", {}),
    "decision_failed": ("acceptance", "decisions", {"R1": {"status": "failed"}}),
    "decision_inconclusive": ("acceptance", "decisions", {"R1": {"status": "inconclusive"}}),
    "missing_req_id": ("requirements", "reviewId", ""),
    "bad_digest_len": ("plan", "evidenceDigest", "abcd"),
    "bad_digest_hex": ("acceptance", "evidenceDigest", "z" * 64),
}


def _load_tool(module_name: str):
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        pytest.fail(f"missing tool module {module_name}: {exc}")


def _cli_code(fn, argv: list[str]) -> int:
    try:
        return int(fn(argv))
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1


def _git_init_repo(base_dir: Path, files: dict[str, str]) -> tuple[Path, str]:
    repo = base_dir / "repo"
    repo.mkdir()
    skill_dst = repo / ".agents/skills/clean-contour-check/SKILL.md"
    skill_dst.parent.mkdir(parents=True)
    skill_dst.write_text(SKILL_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    for rel, content in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    subprocess.run([GIT, "init", "-q", "-b", "main"], cwd=repo, check=True)  # noqa: S603
    subprocess.run([GIT, "add", "-A"], cwd=repo, check=True)  # noqa: S603
    cmd = [GIT, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"]
    subprocess.run(cmd, cwd=repo, check=True)  # noqa: S603
    rev = subprocess.check_output([GIT, "rev-parse", "HEAD"], cwd=repo, text=True)  # noqa: S603
    return repo, rev.strip()


def _make_mock(base_dir: Path) -> str:
    mock = base_dir / "mock_bb.py"
    mock.write_text(MOCK_STRICT, encoding="utf-8")
    mock.chmod(0o755)
    return str(mock)


def _run_jev(repo: Path, args: list[str], mode: str = "clean") -> subprocess.CompletedProcess:
    env = {"MOCK_MODE": mode, "PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT)}
    cmd = [sys.executable, str(SCRIPT), *args]
    return subprocess.run(  # noqa: S603
        cmd, cwd=repo, env=env, capture_output=True, text=True, check=False,
    )


def _write_waiver(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _valid_waiver_doc(head: str, entries: list[dict]) -> dict:
    return {"head_sha": head, "reviewer": REVIEWER, "waivers": entries}


def _valid_receipts(head: str = HEAD_SHA) -> dict:
    rid = "11111111-1111-1111-1111-111111111111"
    pid = "22222222-2222-2222-2222-222222222222"
    aid = "33333333-3333-3333-3333-333333333333"
    return {
        "requirements": {"reviewId": rid, "stage": "requirements", "status": "passed",
                         "evidenceDigest": DIGEST},
        "plan": {"reviewId": pid, "parentReviewId": rid, "stage": "plan", "status": "passed",
                 "evidenceDigest": DIGEST},
        "acceptance": {"reviewId": aid, "parentReviewId": pid, "stage": "acceptance",
                       "status": "passed", "revision": head, "evidenceDigest": DIGEST,
                       "decisions": {"R1": {"status": "passed"}}},
    }


def _write_clean_lume(root: Path) -> None:
    files = {
        "__init__.py": "",
        "contracts/ir.py": "from dataclasses import dataclass\n@dataclass\nclass N:\n    x: int\n",
        "contracts/rng.py": "from typing import Protocol\nclass Rng(Protocol):\n    pass\n",
        "inference/dp.py": "def solve(items: list[int]) -> int:\n    return sum(items)\n",
        "config_loader.py": 'import os\ndef port():\n    return os.environ.get("PORT", "80")\n',
        "ingest/decode_json.py": 'def dec(raw: dict) -> int:\n    return int(raw.get("x", 0))\n',
        "cli.py": "from datetime import datetime\ndef now():\n    return str(datetime.now())\n",
        "studio/panel.py": "import time\n\ndef tick() -> float:\n    return time.time()\n",
    }
    for rel, body in files.items():
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(body, encoding="utf-8")


# ---------------------------------------------------------------- clean_contour_jev


def test_card_search_and_skill_cover_27_cards():
    keys = set(clean_contour_jev.CARD_SEARCH)
    assert keys == EXPECTED_CARDS
    assert len(keys) == 27
    blocks = clean_contour_jev.card_blocks(ROOT)
    assert set(blocks) == EXPECTED_CARDS
    assert "C19" not in blocks and "C28" not in blocks
    assert all(blocks[card].startswith(f"## {card}. ") for card in EXPECTED_CARDS)


@pytest.mark.parametrize(("card", "snippet"), NEW_CARD_SNIPPETS)
def test_card_search_matches_new_cards(card: str, snippet: str):
    signs = clean_contour_jev.CARD_SEARCH.get(card, ())
    assert signs, f"no patterns registered for {card}"
    assert any(pattern.search(snippet) for _, pattern in signs), f"{card} missed: {snippet!r}"


def test_json_and_text_reports_have_extended_counts(tmp_path: Path):
    src_a = 'version.status = "ready"\ndef trip_verdict(trip):\n    return trip.state\n'
    src_b = 'def other(ev):\n    return any(e.type == "x" for e in ev)\n'
    repo, _ = _git_init_repo(tmp_path, {"pkg/a.py": src_a, "pkg/b.py": src_b})
    mock = _make_mock(tmp_path)
    res = _run_jev(repo, ["--area", "pkg/", "--json", "--bb-command", mock], mode="mixed")
    assert res.returncode == 0
    counts = json.loads(res.stdout)["counts"]
    required = {"candidates", "discarded", "escalated", "manual", "measured", "unmeasured"}
    assert required <= set(counts)
    assert all(type(counts[key]) is int and counts[key] >= 0 for key in required)
    assert (counts["candidates"], counts["discarded"], counts["manual"]) == (3, 1, 1)
    assert counts["escalated"] == 2
    assert counts["measured"] + counts["unmeasured"] <= counts["candidates"]
    text = _run_jev(repo, ["--area", "pkg/", "--bb-command", mock], mode="mixed")
    for label in ("measured", "unmeasured", "manual", "escalated"):
        assert label in text.stdout


def test_strict_allows_empty_and_all_clean(tmp_path: Path):
    files = {"pkg/empty.py": "VALUE = 1\n", "pkg/ok.py": 'version.status = "ready"\n'}
    repo, _ = _git_init_repo(tmp_path, files)
    mock = _make_mock(tmp_path)
    empty = _run_jev(repo, ["--area", "pkg/empty.py", "--strict", "--bb-command", mock])
    assert empty.returncode == 0
    clean = _run_jev(repo, ["--area", "pkg/ok.py", "--strict", "--bb-command", mock])
    assert clean.returncode == 0


@pytest.mark.parametrize("mode", ["dirty", "unclear", "low_clean", "error", "bad_json", "timeout"])
def test_strict_blocks_non_clean_or_failed_jev(tmp_path: Path, mode: str):
    repo, _ = _git_init_repo(tmp_path, {"pkg/one.py": 'version.status = "ready"\n'})
    mock = _make_mock(tmp_path)
    extra = ["--timeout", "0.2"] if mode == "timeout" else []
    args = ["--area", "pkg/one.py", "--strict", "--bb-command", mock, *extra]
    assert _run_jev(repo, args, mode=mode).returncode == 1


def test_strict_blocks_manual_and_request_limit(tmp_path: Path):
    files = {
        "pkg/manual.py": "def trip_verdict(trip):\n    return trip.state\n",
        "pkg/norm.py": 'version.status = "ready"\n',
    }
    repo, _ = _git_init_repo(tmp_path, files)
    mock = _make_mock(tmp_path)
    man = _run_jev(repo, ["--area", "pkg/manual.py", "--strict", "--bb-command", mock])
    assert man.returncode == 1
    lim = _run_jev(repo, ["--area", "pkg/norm.py", "--max-requests", "0", "--strict",
                          "--bb-command", mock])
    assert lim.returncode == 1


def test_strict_waiver_accepts_covered_dirty_and_manual(tmp_path: Path):
    files = {
        "pkg/d.py": 'version.status = "ready"\n',
        "pkg/m.py": "def trip_verdict(trip):\n    return trip.state\n",
    }
    repo, head = _git_init_repo(tmp_path, files)
    mock = _make_mock(tmp_path)
    entries = [
        {"path": "pkg/d.py", "line": 1, "card": "C4", "verdict": "clean", "reason": VALID_REASON},
        {"path": "pkg/m.py", "line": 1, "card": "C5", "verdict": "clean", "reason": VALID_REASON},
    ]
    waiver = _write_waiver(tmp_path / "waiver.json", _valid_waiver_doc(head, entries))
    args = ["--area", "pkg/", "--strict", "--waiver-file", str(waiver), "--bb-command", mock]
    assert _run_jev(repo, args, mode="dirty").returncode == 0


@pytest.mark.parametrize("kind", [
    "stale_head", "short_head", "missing_reviewer", "short_reason", "blank_reason",
    "non_clean_verdict", "wrong_line", "wrong_card", "wrong_path", "null_json",
    "broken_json", "missing_file", "waivers_not_list",
])
def test_strict_waiver_rejects_invalid_cases(tmp_path: Path, kind: str):
    repo, head = _git_init_repo(tmp_path, {"pkg/d.py": 'version.status = "ready"\n'})
    mock = _make_mock(tmp_path)
    waiver = tmp_path / "bad_waiver.json"
    entry = {"path": "pkg/d.py", "line": 1, "card": "C4",
             "verdict": "clean", "reason": VALID_REASON}
    doc = _valid_waiver_doc(head, [entry])
    _mutate_waiver(waiver, doc, kind)
    args = ["--area", "pkg/d.py", "--strict", "--waiver-file", str(waiver), "--bb-command", mock]
    assert _run_jev(repo, args, mode="dirty").returncode == 1


def _mutate_waiver(path: Path, doc: dict, kind: str) -> None:
    if kind == "missing_file":
        return
    if kind == "broken_json":
        path.write_text("{not json", encoding="utf-8")
        return
    if kind == "null_json":
        path.write_text("null", encoding="utf-8")
        return
    updates = {
        "stale_head": ("head_sha", OTHER_SHA),
        "short_head": ("head_sha", "abc123"),
        "missing_reviewer": ("reviewer", "  "),
        "waivers_not_list": ("waivers", {}),
    }
    if kind in updates:
        doc[updates[kind][0]] = updates[kind][1]
    else:
        entry_updates = {
            "short_reason": ("reason", "short"),
            "blank_reason": ("reason", "   "),
            "non_clean_verdict": ("verdict", "dirty"),
            "wrong_line": ("line", 99),
            "wrong_card": ("card", "C1"),
            "wrong_path": ("path", "pkg/other.py"),
        }
        doc["waivers"][0][entry_updates[kind][0]] = entry_updates[kind][1]
    _write_waiver(path, doc)


# ---------------------------------------------------------------- lume_ast_guards


def test_lume_ast_guards_clean_and_selftest(tmp_path: Path):
    guards = _load_tool("tools.lume_ast_guards")
    clean_root = tmp_path / "lume"
    _write_clean_lume(clean_root)
    assert guards.scan_root(clean_root) == []
    assert guards.main(["--root", str(clean_root)]) == 0
    assert guards.main(["--selftest"]) == 0
    empty_root = tmp_path / "empty_lume"
    empty_root.mkdir()
    assert guards.main(["--root", str(empty_root)]) == 0
    assert _cli_code(guards.main, ["--unknown-flag"]) == 2
    if (ROOT / "lume").is_dir():
        assert guards.main(["--root", str(ROOT / "lume")]) == 0


@pytest.mark.parametrize(("rule", "rel_path", "code"), GUARD_CASES)
def test_lume_ast_guards_detect_core_rules(tmp_path: Path, rule: str, rel_path: str, code: str):
    guards = _load_tool("tools.lume_ast_guards")
    root = tmp_path / "lume"
    target = root / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(code, encoding="utf-8")
    found = guards.scan_root(root)
    matched = [it for it in found if it.code == rule and rel_path in str(it.path) and it.line >= 1]
    assert matched
    assert guards.main(["--root", str(root)]) == 1


@pytest.mark.parametrize("term", DOMAIN_TERMS)
@pytest.mark.parametrize("shape", ["ident", "string", "comment"])
def test_lume_ast_guards_inference_domain_leak(tmp_path: Path, term: str, shape: str):
    guards = _load_tool("tools.lume_ast_guards")
    root = tmp_path / "lume"
    target = root / "inference/solver.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    samples = {
        "ident": f"def count_{term}_items():\n    return 0\n",
        "string": f'TAG = "max_{term.upper()}"\n',
        "comment": f"# handle {term.capitalize()} layout\nX = 1\n",
    }
    target.write_text(samples[shape], encoding="utf-8")
    found = guards.scan_root(root)
    assert any(item.code == "LUME_INFERENCE_DOMAIN_LEAK" and item.line >= 1 for item in found)
    assert guards.main(["--root", str(root)]) == 1


def test_lume_ast_guards_allows_domain_term_outside_inference_and_rejects_syntax(tmp_path: Path):
    guards = _load_tool("tools.lume_ast_guards")
    root = tmp_path / "lume"
    (root / "domain").mkdir(parents=True)
    (root / "domain/arch.py").write_text("window_count = 4\n", encoding="utf-8")
    assert guards.scan_root(root) == []
    (root / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
    assert guards.main(["--root", str(root)]) == 1


# ---------------------------------------------------------------- jev_receipt_gate


def test_jev_receipt_gate_valid_selftest_and_cli(tmp_path: Path):
    gate = _load_tool("tools.jev_receipt_gate")
    path = tmp_path / "receipts.json"
    path.write_text(json.dumps(_valid_receipts(HEAD_SHA)), encoding="utf-8")
    assert gate.verify_receipt_chain(path, HEAD_SHA) == []
    assert gate.main(["--receipts", str(path), "--head", HEAD_SHA]) == 0
    assert gate.main(["--selftest"]) == 0
    assert _cli_code(gate.main, ["--unknown-flag"]) == 2
    assert gate.main(["--receipts", str(path), "--head", "not-a-sha"]) == 1


@pytest.mark.parametrize("mutation", [
    "stale_revision", "short_revision", "broken_plan_parent", "broken_acceptance_parent",
    "wrong_req_stage", "wrong_plan_stage", "wrong_acc_stage", "req_inconclusive", "plan_failed",
    "acc_inconclusive", "empty_decisions", "decision_failed", "decision_inconclusive",
    "missing_req_id", "bad_digest_len", "bad_digest_hex", "missing_digest",
    "null_json", "broken_json", "missing_file",
])
def test_jev_receipt_gate_rejects_mutations(tmp_path: Path, mutation: str):
    gate = _load_tool("tools.jev_receipt_gate")
    path = tmp_path / "receipts.json"
    doc = _valid_receipts(HEAD_SHA)
    _mutate_receipts(path, doc, mutation)
    assert gate.verify_receipt_chain(path, HEAD_SHA)
    assert gate.main(["--receipts", str(path), "--head", HEAD_SHA]) == 1


def _mutate_receipts(path: Path, doc: dict, mutation: str) -> None:
    if mutation == "missing_file":
        return
    if mutation == "broken_json":
        path.write_text("{broken", encoding="utf-8")
        return
    if mutation == "null_json":
        path.write_text("null", encoding="utf-8")
        return
    if mutation == "missing_digest":
        del doc["requirements"]["evidenceDigest"]
    else:
        stage, field, value = RECEIPT_EDITS[mutation]
        doc[stage][field] = value
    path.write_text(json.dumps(doc), encoding="utf-8")

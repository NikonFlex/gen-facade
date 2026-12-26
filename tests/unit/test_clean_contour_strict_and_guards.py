"""Тесты gf#872: clean_contour_jev --strict, lume_ast_guards и jev_receipt_gate."""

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
    ("LUME_GLOBAL_RANDOM", "domain/r5.py", "from numpy import random\nx = random.randint(1, 3)\n"),
    ("LUME_WALL_CLOCK", "domain/t1.py", "from datetime import datetime\nT = datetime.now()\n"),
    ("LUME_WALL_CLOCK", "domain/t2.py", "from datetime import datetime\nT = datetime.utcnow()\n"),
    ("LUME_WALL_CLOCK", "domain/t3.py", "import time\nT = time.time()\n"),
    ("LUME_WALL_CLOCK", "domain/t4.py", "from time import time\nx = time()\n"),
    ("LUME_WALL_CLOCK", "domain/t5.py", "from datetime import datetime as dt\nx = dt.now()\n"),
    ("LUME_RAW_ENV", "domain/e1.py", 'import os\nV = os.environ["MODE"]\n'),
    ("LUME_RAW_ENV", "domain/e2.py", 'import os\nV = os.getenv("MODE")\n'),
    ("LUME_RAW_ENV", "domain/e3.py", 'import os as o\nx = o.getenv("X")\n'),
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
    "req_parent_str": ("requirements", "parentReviewId", "unrelated"),
    "req_parent_list": ("requirements", "parentReviewId", []),
    "stale_freshness": ("acceptance", "freshness", "stale"),
    "non_str_freshness": ("acceptance", "freshness", 123),
    "dup_review_id": ("acceptance", "reviewId", "11111111-1111-1111-1111-111111111111"),
}

WAIVER_TOP_EDITS: dict[str, tuple[str, object]] = {
    "stale_head": ("head_sha", OTHER_SHA),
    "short_head": ("head_sha", "abc123"),
    "missing_reviewer": ("reviewer", "  "),
    "waivers_not_list": ("waivers", {}),
    "entry_not_dict": ("waivers", ["bad"]),
}

WAIVER_ENTRY_EDITS: dict[str, tuple[str, object]] = {
    "short_reason": ("reason", "short"),
    "blank_reason": ("reason", "   "),
    "non_clean_verdict": ("verdict", "dirty"),
    "wrong_line": ("line", 99),
    "bool_line": ("line", True),
    "wrong_card": ("card", "C1"),
    "empty_card": ("card", "  "),
    "wrong_path": ("path", "pkg/other.py"),
    "empty_path": ("path", "   "),
    "parent_traversal": ("path", "../pkg/d.py"),
    "abs_path": ("path", "/pkg/d.py"),
    "win_backslash": ("path", r"C:\pkg\d.py"),
    "win_slash": ("path", "C:/pkg/d.py"),
}

SCOPE_GUARD_CASES: tuple[tuple[str, str], ...] = (
    ("LUME_WALL_CLOCK", "import time\n\ndef now():\n    return time.time()\n\n"
                        "def fmt(ev):\n    time = ev.time\n    return str(time)\n"),
    ("LUME_RAW_ENV", 'import os\n\ndef env():\n    return os.getenv("MODEL")\n\n'
                     "def fmt(dev):\n    os = dev.os\n    return str(os)\n"),
    ("LUME_GLOBAL_RANDOM", "import numpy\n\ndef draw():\n    return numpy.random.rand()\n\n"
                           "def fmt(b):\n    numpy = b.numpy\n    return str(numpy)\n"),
    ("LUME_WALL_CLOCK", "from datetime import datetime\n\ndef now():\n    return datetime.now()\n\n"
                        "def fmt(ev):\n    datetime = ev.datetime\n    return str(datetime)\n"),
    ("LUME_WALL_CLOCK", "import time\n\ndef check(ev):\n    val = time.time()\n"
                        "    time = ev.time\n    return val, time\n"),
)

TARGET_SUBEXPR_CASES: tuple[tuple[str, str], ...] = (
    ("LUME_WALL_CLOCK", "import time\nout = {}\nout[time.time()] = 1\n"),
    ("LUME_RAW_GET", 'def f(raw):\n    out = {}\n    out[raw.get("x", 0)] = 1\n'),
    ("LUME_RAW_ENV", 'import os\nout = {}\nout[os.getenv("MODEL")] = 1\n'),
    ("LUME_RAW_ENV", 'import os\nos.environ["MODEL"] = "dev"\n'),
    ("LUME_GLOBAL_RANDOM", "import numpy\nout = {}\nout[numpy.random.randint(10)] = 1\n"),
    ("LUME_WALL_CLOCK", "import time\nout = {}\nfor out[time.time()] in [1]:\n    pass\n"),
    ("LUME_WALL_CLOCK", "import time\nfrom contextlib import nullcontext\n"
                        "out = {}\nwith nullcontext(1) as out[time.time()]:\n    pass\n"),
    ("LUME_WALL_CLOCK", "import time\nf = lambda *, t=time.time(): t\n"),
    ("LUME_WALL_CLOCK", "import time\ndef f(x: time.time()) -> None:\n    pass\n"),
    ("LUME_WALL_CLOCK", "import time\nx: int = 1\ny: time.time() = 2\n"),
)

CLASS_SCOPE_CASES: tuple[tuple[str, str], ...] = (
    ("LUME_WALL_CLOCK", "import time\nclass Event:\n    time = 0\n"
                        "    def run(self):\n        return time.time()\n"),
    ("LUME_WALL_CLOCK", "from datetime import datetime\nclass Event:\n    datetime = 0\n"
                        "    def run(self):\n        return datetime.now()\n"),
    ("LUME_RAW_ENV", 'import os\nclass Event:\n    os = 0\n'
                     '    def run(self):\n        return os.getenv("X")\n'),
    ("LUME_GLOBAL_RANDOM", "import numpy\nclass Event:\n    numpy = 0\n"
                           "    def run(self):\n        return numpy.random.rand()\n"),
)


def _load_tool(module_name: str):
    return importlib.import_module(module_name)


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


def _run_jev_inproc(
    repo: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], mode: str = "clean"
) -> int:
    monkeypatch.chdir(repo)
    monkeypatch.setenv("MOCK_MODE", mode)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), *args])
    return clean_contour_jev.main()


def _write_waiver(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def _valid_waiver_doc(head: str, entries: list[dict]) -> dict:
    return {"head_sha": head, "reviewer": REVIEWER, "waivers": entries}


def _waiver_entry(rel_path: str, line: int, card: str) -> dict:
    return {"path": rel_path, "line": line, "card": card, "verdict": "clean",
            "reason": VALID_REASON}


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


def test_scan_finds_c18_orm_and_c25_sample(tmp_path: Path):
    files = {
        "pkg/pay.py": (
            "def mark_paid(session, invoice):\n    session.add(invoice)\n"
            '    session.commit()\n    return "paid"\n'
        ),
        "pkg/pick.py": "def pick():\n    return random.sample([1, 2], 1)\n",
    }
    repo, _ = _git_init_repo(tmp_path, files)
    scope = clean_contour_jev.area_scope(repo, ["pkg/"])
    cands = clean_contour_jev.candidates_from(repo, clean_contour_jev.scan(repo, scope))
    assert any(c.card == "C18" and c.path == "pkg/pay.py" for c in cands)
    assert any(c.card == "C25" and c.path == "pkg/pick.py" for c in cands)


def test_c29_never_auto_discarded_by_weak_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    repo, _ = _git_init_repo(
        tmp_path, {"tests/test_guard.py": 'def test_x():\n    assert_transition(TABLE, "a", "b")\n'}
    )
    mock = _make_mock(tmp_path)
    args = ["--area", "tests/test_guard.py", "--strict", "--json", "--bb-command", mock]
    rc = _run_jev_inproc(repo, monkeypatch, args, mode="clean")
    doc = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert any(row["card"] == "C29" for row in doc["escalated"])
    assert not any(row["card"] == "C29" for row in doc["discarded"])


def test_json_and_text_reports_have_extended_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    src_a = 'version.status = "ready"\ndef trip_verdict(trip):\n    return trip.state\n'
    src_b = 'def other(ev):\n    return any(e.type == "x" for e in ev)\n'
    repo, _ = _git_init_repo(tmp_path, {"pkg/a.py": src_a, "pkg/b.py": src_b})
    mock = _make_mock(tmp_path)
    args = ["--area", "pkg/", "--json", "--bb-command", mock]
    assert _run_jev_inproc(repo, monkeypatch, args, mode="mixed") == 0
    counts = json.loads(capsys.readouterr().out)["counts"]
    required = {"candidates", "discarded", "escalated", "manual", "measured", "unmeasured"}
    assert required <= set(counts)
    assert all(type(counts[key]) is int and counts[key] >= 0 for key in required)
    assert (counts["candidates"], counts["discarded"], counts["manual"]) == (3, 1, 1)
    assert counts["escalated"] == 2
    assert counts["measured"] + counts["unmeasured"] <= counts["candidates"]
    text_args = ["--area", "pkg/", "--bb-command", mock]
    assert _run_jev_inproc(repo, monkeypatch, text_args, mode="mixed") == 0
    text_out = capsys.readouterr().out
    for label in ("measured", "unmeasured", "manual", "escalated"):
        assert label in text_out


def test_strict_allows_empty_and_all_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    files = {"pkg/empty.py": "VALUE = 1\n", "pkg/ok.py": 'version.status = "ready"\n'}
    repo, _ = _git_init_repo(tmp_path, files)
    mock = _make_mock(tmp_path)
    empty = ["--area", "pkg/empty.py", "--strict", "--bb-command", mock]
    assert _run_jev_inproc(repo, monkeypatch, empty) == 0
    clean = ["--area", "pkg/ok.py", "--strict", "--bb-command", mock]
    assert _run_jev_inproc(repo, monkeypatch, clean) == 0


@pytest.mark.parametrize("mode", ["dirty", "unclear", "low_clean", "error", "bad_json", "timeout"])
def test_strict_blocks_non_clean_or_failed_jev(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
):
    repo, _ = _git_init_repo(tmp_path, {"pkg/one.py": 'version.status = "ready"\n'})
    mock = _make_mock(tmp_path)
    extra = ["--timeout", "0.2"] if mode == "timeout" else []
    args = ["--area", "pkg/one.py", "--strict", "--bb-command", mock, *extra]
    assert _run_jev_inproc(repo, monkeypatch, args, mode=mode) == 1


def test_strict_blocks_manual_and_request_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    files = {
        "pkg/manual.py": "def trip_verdict(trip):\n    return trip.state\n",
        "pkg/norm.py": 'version.status = "ready"\n',
    }
    repo, _ = _git_init_repo(tmp_path, files)
    mock = _make_mock(tmp_path)
    assert _run_jev_inproc(repo, monkeypatch, ["--area", "pkg/manual.py", "--strict",
                                               "--bb-command", mock]) == 1
    assert _run_jev_inproc(repo, monkeypatch, ["--area", "pkg/norm.py", "--max-requests", "0",
                                               "--strict", "--bb-command", mock]) == 1


@pytest.mark.parametrize("json_flag", [[], ["--json"]])
@pytest.mark.parametrize("waiver_args", [[], ["--waiver-file", "/dev/null"]])
def test_strict_blocks_list_candidates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, json_flag: list[str], waiver_args: list[str]
):
    repo, _ = _git_init_repo(tmp_path, {"pkg/m.py": "def trip_verdict(t):\n    return t.state\n"})
    args = ["--strict", "--list-candidates", "--area", "pkg/m.py", *waiver_args, *json_flag]
    assert _run_jev_inproc(repo, monkeypatch, args) == 1


def test_strict_waiver_accepts_covered_and_non_strict_allows_valid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    files = {
        "pkg/d.py": 'version.status = "ready"\n',
        "pkg/m.py": "def trip_verdict(trip):\n    return trip.state\n",
    }
    repo, head = _git_init_repo(tmp_path, files)
    mock = _make_mock(tmp_path)
    entries = [_waiver_entry("pkg/d.py", 1, "C4"), _waiver_entry("pkg/m.py", 1, "C5")]
    waiver = _write_waiver(tmp_path / "waiver.json", _valid_waiver_doc(head, entries))
    args = ["--area", "pkg/", "--strict", "--waiver-file", str(waiver), "--bb-command", mock]
    assert _run_jev_inproc(repo, monkeypatch, args, mode="dirty") == 0
    non_strict = ["--area", "pkg/d.py", "--max-requests", "0", "--waiver-file", str(waiver)]
    assert _run_jev_inproc(repo, monkeypatch, non_strict) == 0


def _pair_collision_repo(base_dir: Path, alt_path: str) -> tuple[Path, str, Path]:
    repo, head = _git_init_repo(
        base_dir, {"pkg/a.py": 'o.status = "paid"\n', alt_path: 'o.status = "paid"\n'}
    )
    one = _write_waiver(base_dir / "one.json", _valid_waiver_doc(
        head, [_waiver_entry("pkg/a.py", 1, "C4")],
    ))
    return repo, head, one


def test_waiver_path_collision_dot_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    repo, head, one = _pair_collision_repo(tmp_path, ".pkg/a.py")
    base = ["--area", ".pkg", "pkg", "--strict", "--max-requests", "0"]
    assert _run_jev_inproc(repo, monkeypatch, [*base, "--waiver-file", str(one)]) == 1
    both = _write_waiver(tmp_path / "both.json", _valid_waiver_doc(
        head, [_waiver_entry(".pkg/a.py", 1, "C4"), _waiver_entry("pkg/a.py", 1, "C4")],
    ))
    assert _run_jev_inproc(repo, monkeypatch, [*base, "--waiver-file", str(both)]) == 0


def test_waiver_backslash_literal_no_collision(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    repo, _, one = _pair_collision_repo(tmp_path, r"pkg\a.py")
    common = ["--area", "pkg", r":(literal)pkg\a.py", "--strict", "--waiver-file", str(one)]
    assert _run_jev_inproc(repo, monkeypatch, [*common, "--max-requests", "0"]) == 1
    assert _run_jev_inproc(repo, monkeypatch, [*common, "--list-candidates"]) == 1


@pytest.mark.parametrize("kind", [
    "null_json", "broken_json", "missing_file",
    *WAIVER_TOP_EDITS, *WAIVER_ENTRY_EDITS,
])
def test_strict_waiver_rejects_invalid_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
):
    repo, head = _git_init_repo(tmp_path, {"pkg/d.py": 'version.status = "ready"\n'})
    mock = _make_mock(tmp_path)
    waiver = tmp_path / "bad_waiver.json"
    doc = _valid_waiver_doc(head, [_waiver_entry("pkg/d.py", 1, "C4")])
    _mutate_waiver(waiver, doc, kind)
    if kind in {"parent_traversal", "abs_path", "win_backslash", "win_slash"}:
        _, errors = clean_contour_jev.load_waivers(waiver, head)
        assert errors
    args = ["--area", "pkg/d.py", "--strict", "--waiver-file", str(waiver), "--bb-command", mock]
    assert _run_jev_inproc(repo, monkeypatch, args, mode="dirty") == 1


def _mutate_waiver(path: Path, doc: dict, kind: str) -> None:
    if kind == "missing_file":
        return
    if kind == "broken_json":
        path.write_text("{not json", encoding="utf-8")
        return
    if kind == "null_json":
        path.write_text("null", encoding="utf-8")
        return
    if kind in WAIVER_TOP_EDITS:
        field, value = WAIVER_TOP_EDITS[kind]
        doc[field] = value
    else:
        field, value = WAIVER_ENTRY_EDITS[kind]
        doc["waivers"][0][field] = value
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


def test_lume_ast_guards_allows_injected_rng(tmp_path: Path):
    guards = _load_tool("tools.lume_ast_guards")
    target = tmp_path / "lume/model/sampler.py"
    target.parent.mkdir(parents=True)
    target.write_text("def draw(rng):\n    return rng.random()\n", encoding="utf-8")
    assert guards.scan_root(tmp_path / "lume") == []
    assert guards.main(["--root", str(tmp_path / "lume")]) == 0


def _assert_guard_rule(tmp_path: Path, rel_name: str, source: str, rule: str) -> None:
    guards = _load_tool("tools.lume_ast_guards")
    root = tmp_path / "lume"
    target = root / rel_name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")
    assert any(item.code == rule for item in guards.scan_root(root))
    assert guards.main(["--root", str(root)]) == 1


@pytest.mark.parametrize(("rule", "source"), SCOPE_GUARD_CASES)
def test_lume_ast_guards_lexical_scope_isolation(tmp_path: Path, rule: str, source: str):
    _assert_guard_rule(tmp_path, "domain/check.py", source, rule)


@pytest.mark.parametrize(("rule", "source"), TARGET_SUBEXPR_CASES)
def test_lume_ast_guards_target_subexpressions_and_annotations(
    tmp_path: Path, rule: str, source: str
):
    _assert_guard_rule(tmp_path, "domain/case.py", source, rule)


@pytest.mark.parametrize(("rule", "source"), CLASS_SCOPE_CASES)
def test_lume_ast_guards_class_scope_does_not_shadow_methods(
    tmp_path: Path, rule: str, source: str
):
    _assert_guard_rule(tmp_path, "domain/cls_case.py", source, rule)


def test_lume_ast_guards_class_method_param_shadows_clean(tmp_path: Path):
    guards = _load_tool("tools.lume_ast_guards")
    root = tmp_path / "lume"
    target = root / "domain/cls_clean.py"
    target.parent.mkdir(parents=True)
    target.write_text(
        "import time\nclass Event:\n    time = 0\n    def run(self, time):\n"
        "        return str(time)\n\n"
        "class S:\n    random = 0\n    def draw(self, random):\n"
        "        return random.random()\n",
        encoding="utf-8",
    )
    assert guards.scan_root(root) == []


def test_lume_ast_guards_shadowed_local_is_clean(tmp_path: Path):
    guards = _load_tool("tools.lume_ast_guards")
    target = tmp_path / "lume/domain/local_names.py"
    target.parent.mkdir(parents=True)
    target.write_text(
        "def fmt(time):\n    return str(time)\n\n"
        "def draw(random):\n    return random.random()\n",
        encoding="utf-8",
    )
    assert guards.scan_root(tmp_path / "lume") == []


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
    doc = _valid_receipts(HEAD_SHA)
    doc["requirements"]["parentReviewId"] = None
    doc["acceptance"]["freshness"] = "current"
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert gate.verify_receipt_chain(path, HEAD_SHA) == []
    assert gate.main(["--receipts", str(path), "--head", HEAD_SHA]) == 0
    assert gate.main(["--selftest"]) == 0
    assert _cli_code(gate.main, ["--unknown-flag"]) == 2
    assert gate.main(["--receipts", str(path), "--head", "not-a-sha"]) == 1


@pytest.mark.parametrize("mutation", [
    "missing_digest", "null_json", "broken_json", "missing_file", *RECEIPT_EDITS,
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

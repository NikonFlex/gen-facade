#!/usr/bin/env python3
"""Гейт проверки цепочки квитанций Jev (requirements -> plan -> acceptance).

    python3 tools/jev_receipt_gate.py --receipts PATH --head SHA
    python3 tools/jev_receipt_gate.py --selftest
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # pragma: no cover
from tools.script_common import print_problems, report  # noqa: E402

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
STAGES: tuple[str, ...] = ("requirements", "plan", "acceptance")
PASSED = "passed"


def _load_doc(path: Path) -> tuple[dict | None, list[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, [f"не удалось прочитать квитанции: {exc}"]
    if not isinstance(data, dict):
        return None, ["файл квитанций должен быть JSON-объектом"]
    return data, []


def _check_stage(name: str, item: object) -> list[str]:
    if not isinstance(item, dict):
        return [f"стадия {name}: отсутствует объект"]
    errors: list[str] = []
    if item.get("stage") != name:
        errors.append(f"стадия {name}: поле stage={item.get('stage')!r}")
    if item.get("status") != PASSED:
        errors.append(f"стадия {name}: статус {item.get('status')!r} != {PASSED!r}")
    review_id = item.get("reviewId")
    if not isinstance(review_id, str) or not review_id.strip():
        errors.append(f"стадия {name}: отсутствует reviewId")
    digest = item.get("evidenceDigest")
    if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
        errors.append(f"стадия {name}: невалидный evidenceDigest")
    return errors


def _check_links(doc: dict, head_sha: str) -> list[str]:
    req = doc.get("requirements")
    plan = doc.get("plan")
    acc = doc.get("acceptance")
    if not (isinstance(req, dict) and isinstance(plan, dict) and isinstance(acc, dict)):
        return []
    errors: list[str] = []
    if "parentReviewId" in req and req["parentReviewId"] is not None:
        errors.append("у корня requirements.parentReviewId обязан быть None")
    ids = [req.get("reviewId"), plan.get("reviewId"), acc.get("reviewId")]
    if all(isinstance(rid, str) and rid.strip() for rid in ids) and len(set(ids)) != 3:
        errors.append("reviewId стадий должны быть попарно различны")
    if plan.get("parentReviewId") != req.get("reviewId"):
        errors.append("разорвана связь plan.parentReviewId -> requirements.reviewId")
    if acc.get("parentReviewId") != plan.get("reviewId"):
        errors.append("разорвана связь acceptance.parentReviewId -> plan.reviewId")
    revision = acc.get("revision")
    if not isinstance(revision, str) or not SHA1_RE.fullmatch(revision) or revision != head_sha:
        errors.append(f"устаревшая или невалидная acceptance.revision={revision!r}")
    freshness = acc.get("freshness")
    if freshness is not None and freshness != "current":
        errors.append(f"недопустимое acceptance.freshness={freshness!r}")
    return errors


def _check_decisions(acc: object) -> list[str]:
    if not isinstance(acc, dict):
        return []
    decisions = acc.get("decisions")
    if not isinstance(decisions, dict) or not decisions:
        return ["acceptance.decisions должен быть непустым объектом"]
    errors: list[str] = []
    for req_id, body in decisions.items():
        if not isinstance(body, dict) or body.get("status") != PASSED:
            errors.append(f"решение по {req_id!r} не в статусе {PASSED!r}")
    return errors


def verify_receipt_chain(receipts_path: Path, head_sha: str) -> list[str]:
    if not SHA1_RE.fullmatch(head_sha):
        return [f"невалидный head_sha: {head_sha!r}"]
    doc, errors = _load_doc(receipts_path)
    if doc is None:
        return errors
    for name in STAGES:
        errors.extend(_check_stage(name, doc.get(name)))
    errors.extend(_check_links(doc, head_sha))
    errors.extend(_check_decisions(doc.get("acceptance")))
    return errors


def _sample_doc(head: str) -> dict:
    rid = "11111111-1111-1111-1111-111111111111"
    pid = "22222222-2222-2222-2222-222222222222"
    aid = "33333333-3333-3333-3333-333333333333"
    digest = "c" * 64
    return {
        "requirements": {
            "reviewId": rid, "stage": "requirements", "status": PASSED, "evidenceDigest": digest,
        },
        "plan": {
            "reviewId": pid, "parentReviewId": rid, "stage": "plan", "status": PASSED,
            "evidenceDigest": digest,
        },
        "acceptance": {
            "reviewId": aid, "parentReviewId": pid, "stage": "acceptance", "status": PASSED,
            "revision": head, "evidenceDigest": digest, "decisions": {"R1": {"status": PASSED}},
        },
    }


def _selftest_checks(path: Path, head: str) -> list[str]:
    cases = (
        ("валидная цепочка", _sample_doc(head), head, False),
        ("устаревшая ревизия", _sample_doc("b" * 40), head, True),
        ("недостаёт стадии", {"requirements": _sample_doc(head)["requirements"]}, head, True),
    )
    results = []
    for label, doc, sha, expect_error in cases:
        path.write_text(json.dumps(doc), encoding="utf-8")
        results.append((label, bool(verify_receipt_chain(path, sha)), expect_error))
    return [f"сбой проверки: {lbl}" for lbl, got, exp in results if got != exp]


def selftest() -> int:
    head = "a" * 40
    with tempfile.TemporaryDirectory() as tmp:
        bad = _selftest_checks(Path(tmp) / "receipts.json", head)
    return report(bad, "цепочка, свежесть и решения проверены")


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw == ["--selftest"]:
        return selftest()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--receipts", required=True, type=Path, help="путь к JSON с квитанциями")
    cli.add_argument("--head", required=True, help="ожидаемый SHA-1 коммита")
    opts = cli.parse_args(raw)
    return print_problems(
        verify_receipt_chain(opts.receipts, opts.head), "jev_receipt_gate: цепочка подтверждена"
    )


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

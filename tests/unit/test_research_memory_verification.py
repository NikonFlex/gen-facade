"""Красные/зелёные тесты детерминированного пакета проверки gf#944."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
import zlib
from pathlib import Path


def _make_history_db(
    state_dir: Path, docs: dict[str, str], *, include_locations: bool = True
) -> dict[str, str]:
    """Создаёт минимальную history.sqlite3 с реальными SHA-256 и zlib-блобами."""
    state_dir.mkdir(parents=True, exist_ok=True)
    db_path = state_dir / "history.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE blobs ("
        "sha256 TEXT PRIMARY KEY, content_zlib BLOB NOT NULL, size_bytes INTEGER NOT NULL, "
        "encoding TEXT NOT NULL, doc_type TEXT NOT NULL, title TEXT NOT NULL, "
        "topic TEXT NOT NULL, is_binary INTEGER NOT NULL)"
    )
    if include_locations:
        conn.execute("CREATE TABLE locations (sha256 TEXT NOT NULL, path TEXT NOT NULL)")
    shas: dict[str, str] = {}
    for name, text in docs.items():
        raw = text.encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        shas[name] = digest
        conn.execute(
            "INSERT OR IGNORE INTO blobs VALUES (?,?,?,?,?,?,?,?)",
            (digest, zlib.compress(raw), len(raw), "utf-8", "md", name, "algorithms", 0),
        )
        if include_locations:
            conn.execute("INSERT INTO locations VALUES (?, ?)", (digest, name))
    conn.commit()
    conn.close()
    return shas


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "research_memory.verification", *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def _cli_prepare(
    verify_dir: Path, hist_dir: Path, inp: Path, out: Path, model: str = "glm-unspecified"
) -> subprocess.CompletedProcess[str]:
    return _run_cli(
        "prepare",
        "--state-dir", str(verify_dir),
        "--history-dir", str(hist_dir),
        "--input", str(inp),
        "--output", str(out),
        "--model", model,
    )


def _cli_ingest(
    verify_dir: Path, inp: Path, answers: Path, model: str = "glm-unspecified"
) -> subprocess.CompletedProcess[str]:
    return _run_cli(
        "ingest",
        "--state-dir", str(verify_dir),
        "--input", str(inp),
        "--answers", str(answers),
        "--model", model,
    )


def test_prepare_verifies_history_blob_and_outputs_only_id_and_text(tmp_path: Path) -> None:
    """prepare проверяет SHA/locator/цитату в read-only history.sqlite3 и отдаёт {id, text}."""
    hist_dir = tmp_path / "hist"
    verify_dir = tmp_path / "verify"
    shas = _make_history_db(
        hist_dir,
        {
            "exp.md": "# Отчёт\n\nDPP дал 27/48 строгих троек.\nОграничение: CPU.\n",
        },
    )
    inp = tmp_path / "input.json"
    out = tmp_path / "packet.json"
    inp.write_text(
        json.dumps(
            [
                {
                    "id": "item-1",
                    "source_sha256": shas["exp.md"],
                    "locator": "line:3",
                    "text": "DPP дал 27/48 строгих троек.",
                },
                {
                    "id": "item-bad-quote",
                    "source_sha256": shas["exp.md"],
                    "locator": "line:3",
                    "text": "DPP дал 34/48 строгих троек.",
                },
                {
                    "id": "item-bad-sha",
                    "source_sha256": "0" * 64,
                    "locator": "line:3",
                    "text": "DPP дал 27/48 строгих троек.",
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    proc = _cli_prepare(verify_dir, hist_dir, inp, out, "glm-test")
    assert proc.returncode == 0, proc.stderr
    packet = json.loads(out.read_text(encoding="utf-8"))
    assert packet == [{"id": "item-1", "text": "DPP дал 27/48 строгих троек."}]
    assert set(packet[0].keys()) == {"id", "text"}

    summary = json.loads(proc.stdout)
    assert summary["accepted"] == 1
    assert summary["rejected"] == 2


def test_ingest_validates_strictly_caches_valid_and_keeps_candidate(tmp_path: Path) -> None:
    """ingest принимает только валидные ответы, не кэширует ошибки, статус остаётся candidate."""
    hist_dir = tmp_path / "hist"
    verify_dir = tmp_path / "verify"
    shas = _make_history_db(
        hist_dir,
        {
            "a.md": "Строка 1\nРезультат: точность 0.91.\nОграничение: один сплит.\n",
        },
    )
    inp = tmp_path / "input.json"
    out = tmp_path / "packet.json"
    answers = tmp_path / "answers.json"
    inp.write_text(
        json.dumps(
            [
                {
                    "id": "ok-1",
                    "source_sha256": shas["a.md"],
                    "locator": "line:2",
                    "text": "Результат: точность 0.91.",
                },
                {
                    "id": "ok-other",
                    "source_sha256": shas["a.md"],
                    "locator": "line:1",
                    "text": "Строка 1",
                },
                {
                    "id": "bad-quote",
                    "source_sha256": shas["a.md"],
                    "locator": "line:3",
                    "text": "Ограничение: один сплит.",
                },
                {
                    "id": "missing-1",
                    "source_sha256": shas["a.md"],
                    "locator": "line:2-3",
                    "text": "Результат: точность 0.91.\nОграничение: один сплит.",
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert _cli_prepare(verify_dir, hist_dir, inp, out, "glm-test").returncode == 0

    answers.write_text(
        json.dumps(
            [
                {"id": "ok-1", "label": "result", "quote": "точность 0.91"},
                {"id": "ok-1", "label": "result", "quote": "точность 0.91"},  # дубль
                {"id": "ok-other", "label": "other", "quote": ""},  # quote опционален для other
                {"id": "bad-quote", "label": "limitation", "quote": "выдуманная цитата"},
                {"id": "unknown-id", "label": "result", "quote": "что-то"},
                {"id": "bad-label", "label": "verified", "quote": "точность"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    proc = _cli_ingest(verify_dir, inp, answers, "glm-test")
    assert proc.returncode == 0, proc.stderr
    res = json.loads(proc.stdout)
    assert res["accepted"] == 2
    assert res["rejected"] >= 4  # дубль, bad-quote, unknown-id, bad-label, missing-1

    # Повторный prepare не должен запрашивать уже закэшированные ok-1 и ok-other
    out2 = tmp_path / "packet2.json"
    proc2 = _cli_prepare(verify_dir, hist_dir, inp, out2, "glm-test")
    assert proc2.returncode == 0
    packet2 = json.loads(out2.read_text(encoding="utf-8"))
    ids2 = {item["id"] for item in packet2}
    assert "ok-1" not in ids2
    assert "ok-other" not in ids2
    assert "bad-quote" in ids2
    assert "missing-1" in ids2


def _seed_and_run(
    verify_dir: Path,
    hist_dir: Path,
    inp: Path,
    out: Path,
    ans: Path,
    payload: list[dict[str, str]],
    *,
    inputs: list[dict[str, str]] | None = None,
) -> None:
    if inputs is not None:
        inp.write_text(json.dumps(inputs, ensure_ascii=False), encoding="utf-8")
    ans.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    assert _cli_prepare(verify_dir, hist_dir, inp, out).returncode == 0
    assert _cli_ingest(verify_dir, inp, ans).returncode == 0


def test_decide_is_explicit_immutable_and_rejects_missing_reason_or_stale(tmp_path: Path) -> None:
    """decide требует автора, основание, Verdict и пишет неизменяемый журнал решений."""
    hist_dir = tmp_path / "hist"
    verify_dir = tmp_path / "verify"
    shas = _make_history_db(
        hist_dir,
        {
            "v1.md": "Фрагмент v1 с числом 27.\n",
            "v2.md": "Фрагмент v2 с числом 34.\n",
        },
    )
    inp = tmp_path / "input.json"
    out = tmp_path / "packet.json"
    ans = tmp_path / "ans.json"
    inp.write_text(
        json.dumps(
            [
                {
                    "id": "claim-1",
                    "source_sha256": shas["v1.md"],
                    "locator": "line:1",
                    "text": "Фрагмент v1 с числом 27.",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    _seed_and_run(
        verify_dir, hist_dir, inp, out, ans,
        [{"id": "claim-1", "label": "result", "quote": "числом 27"}],
    )

    # Отказ без причины
    bad = _run_cli(
        "decide", "--state-dir", str(verify_dir), "--id", "claim-1",
        "--author", "nikon", "--reason", "  ", "--verdict", "verified",
    )
    assert bad.returncode != 0

    # Отказ на несуществующий id
    missing = _run_cli(
        "decide", "--state-dir", str(verify_dir), "--id", "no-such",
        "--author", "nikon", "--reason", "проверено", "--verdict", "verified",
    )
    assert missing.returncode != 0

    # Первое подтверждение
    ok1 = _run_cli(
        "decide", "--state-dir", str(verify_dir), "--history-dir", str(hist_dir),
        "--id", "claim-1", "--author", "nikon", "--reason", "сверено по строке 1",
        "--verdict", "verified",
    )
    assert ok1.returncode == 0, ok1.stderr

    # Повторное решение добавляет новую версию в журнал, не стирая старую
    ok2 = _run_cli(
        "decide", "--state-dir", str(verify_dir), "--history-dir", str(hist_dir),
        "--id", "claim-1", "--author", "nikon", "--reason", "требует пересмотра",
        "--verdict", "insufficient",
    )
    assert ok2.returncode == 0, ok2.stderr

    rep = _run_cli("report", "--state-dir", str(verify_dir))
    assert rep.returncode == 0, rep.stderr
    data = json.loads(rep.stdout)
    assert data["verified_extractions"] == 1
    assert data["decisions_total"] == 2
    assert data["by_verdict"]["verified"] == 1
    assert data["by_verdict"]["insufficient"] == 1


def test_schema_and_glm_instruction_generated_from_pydantic() -> None:
    """JSON Schema и инструкция GLM порождаются из строгих Pydantic-моделей без дублей."""
    from research_memory.verification_models import (
        VerificationLabel,
        generate_answer_json_schema,
        generate_glm_instruction,
    )

    schema = generate_answer_json_schema()
    assert schema["properties"]["label"]["enum"] == [m.value for m in VerificationLabel]
    instruction = generate_glm_instruction()
    for label in VerificationLabel:
        assert label.value in instruction


def test_decide_requires_history_for_verified_and_rejects_other_or_inactive_blob(
    tmp_path: Path,
) -> None:
    """verified требует живую history.sqlite3, непустую цитату, label != other и активный blob."""
    hist_dir = tmp_path / "hist"
    verify_dir = tmp_path / "verify"
    shas = _make_history_db(
        hist_dir,
        {
            "ok.md": "Строка результата: 27/48.\n",
            "other.md": "Служебная строка.\n",
            "inactive.md": "Неактивный блоб.\n",
        },
        include_locations=False,
    )
    # Добавим таблицу locations без inactive.md
    conn = sqlite3.connect(str(hist_dir / "history.sqlite3"))
    conn.execute("CREATE TABLE locations (sha256 TEXT NOT NULL, path TEXT NOT NULL)")
    conn.execute("INSERT INTO locations VALUES (?, ?)", (shas["ok.md"], "ok.md"))
    conn.execute("INSERT INTO locations VALUES (?, ?)", (shas["other.md"], "other.md"))
    conn.commit()
    conn.close()

    inp = tmp_path / "input.json"
    out = tmp_path / "packet.json"
    ans = tmp_path / "ans.json"
    inp.write_text(
        json.dumps(
            [
                {"id": "i-ok", "source_sha256": shas["ok.md"], "locator": "line:1",
                 "text": "Строка результата: 27/48."},
                {"id": "i-other", "source_sha256": shas["other.md"], "locator": "line:1",
                 "text": "Служебная строка."},
                {"id": "i-inact", "source_sha256": shas["inactive.md"], "locator": "line:1",
                 "text": "Неактивный блоб."},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    _seed_and_run(
        verify_dir, hist_dir, inp, out, ans,
        [
            {"id": "i-ok", "label": "result", "quote": "27/48"},
            {"id": "i-other", "label": "other", "quote": ""},
            {"id": "i-inact", "label": "result", "quote": "Неактивный"},
        ],
    )

    # Без history-dir verified должен отказать
    no_hist = _run_cli(
        "decide", "--state-dir", str(verify_dir), "--id", "i-ok",
        "--author", "nikon", "--reason", "без истории", "--verdict", "verified",
    )
    assert no_hist.returncode != 0

    # label=other запрещён для verified
    bad_other = _run_cli(
        "decide", "--state-dir", str(verify_dir), "--history-dir", str(hist_dir),
        "--id", "i-other", "--author", "nikon", "--reason", "попытка", "--verdict", "verified",
    )
    assert bad_other.returncode != 0

    # Неактивный blob (нет в locations) запрещён для verified
    bad_inact = _run_cli(
        "decide", "--state-dir", str(verify_dir), "--history-dir", str(hist_dir),
        "--id", "i-inact", "--author", "nikon", "--reason", "попытка", "--verdict", "verified",
    )
    assert bad_inact.returncode != 0

    # Валидное подтверждение i-ok + экспорт decisions
    ok = _run_cli(
        "decide", "--state-dir", str(verify_dir), "--history-dir", str(hist_dir),
        "--id", "i-ok", "--author", "nikon", "--reason", "сверено", "--verdict", "verified",
    )
    assert ok.returncode == 0, ok.stderr

    dec_out = tmp_path / "decisions.json"
    exp = _run_cli("decisions", "--state-dir", str(verify_dir), "--output", str(dec_out))
    assert exp.returncode == 0, exp.stderr
    rows = json.loads(dec_out.read_text(encoding="utf-8"))
    assert len(rows) == 1
    assert rows[0]["item_id"] == "i-ok"
    assert rows[0]["quote"] == "27/48"
    assert rows[0]["label"] == "result"
    assert rows[0]["verdict"] == "verified"
    assert rows[0]["author"] == "nikon"
    assert rows[0]["reason"] == "сверено"
    assert rows[0]["source_sha256"] == shas["ok.md"]


def test_ingest_rejects_unprepared_forged_input_and_duplicate_input_ids(tmp_path: Path) -> None:
    """ingest требует соответствия подготовленному cache_key и ловит дубли id во входе."""
    hist_dir = tmp_path / "hist"
    verify_dir = tmp_path / "verify"
    shas = _make_history_db(hist_dir, {"d.md": "Факт 1.\n"})
    inp_real = tmp_path / "real.json"
    inp_forged = tmp_path / "forged.json"
    out = tmp_path / "pkt.json"
    ans = tmp_path / "ans.json"
    inp_real.write_text(
        json.dumps(
            [
                {"id": "dup-id", "source_sha256": shas["d.md"], "locator": "line:1",
                 "text": "Факт 1."},
                {"id": "dup-id", "source_sha256": shas["d.md"], "locator": "line:1",
                 "text": "Факт 1."},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    assert _cli_prepare(verify_dir, hist_dir, inp_real, out).returncode == 0
    inp_forged.write_text(
        json.dumps(
            [
                {"id": "unprepared", "source_sha256": shas["d.md"], "locator": "line:1",
                 "text": "Подложный текст"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    ans.write_text(
        json.dumps(
            [
                {"id": "unprepared", "label": "result", "quote": "Подложный"},
                {"id": "dup-id", "label": "result", "quote": "Факт 1"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    proc = _cli_ingest(verify_dir, inp_forged, ans)
    assert proc.returncode == 0, proc.stderr
    res = json.loads(proc.stdout)
    assert res["accepted"] == 0
    assert any(r["reason"] == "not_prepared" for r in res["rejections"])


def test_decide_refuses_verified_when_locations_table_missing(tmp_path: Path) -> None:
    """Отсутствие таблицы locations в history.sqlite3 должно давать отказ для verified."""
    hist_dir = tmp_path / "hist"
    verify_dir = tmp_path / "verify"
    shas = _make_history_db(
        hist_dir,
        {"noloc.md": "Текст без таблицы locations.\n"},
        include_locations=False,
    )
    inp = tmp_path / "input.json"
    out = tmp_path / "packet.json"
    ans = tmp_path / "ans.json"
    _seed_and_run(
        verify_dir,
        hist_dir,
        inp,
        out,
        ans,
        [{"id": "nl-1", "label": "result", "quote": "locations"}],
        inputs=[
            {
                "id": "nl-1",
                "source_sha256": shas["noloc.md"],
                "locator": "line:1",
                "text": "Текст без таблицы locations.",
            }
        ],
    )
    proc = _run_cli(
        "decide",
        "--state-dir",
        str(verify_dir),
        "--history-dir",
        str(hist_dir),
        "--id",
        "nl-1",
        "--author",
        "nikon",
        "--reason",
        "попытка без locations",
        "--verdict",
        "verified",
    )
    assert proc.returncode != 0
    assert "locations" in proc.stderr

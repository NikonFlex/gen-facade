"""Детерминированный пакет проверки кандидатов gf#944 (prepare/ingest/report/decide)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from research_memory.generated.enums import RefusalCode, Verdict
from research_memory.state import MemoryRefusal
from research_memory.verification_models import (
    DEFAULT_MODEL_NAME,
    DEFAULT_RULES_VERSION,
    DecisionRecord,
    IngestReport,
    ModelAnswerItem,
    ModelPacketItem,
    PrepareReport,
    VerificationInputItem,
    VerificationLabel,
    VerificationRejection,
    VerificationReport,
    compute_cache_key,
    extract_line_slice,
    generate_answer_json_schema,
    generate_glm_instruction,
)
from research_memory.verification_repository import (
    HISTORY_DB_NAME,
    VERIFICATION_DB_NAME,
    VerificationReadError,
    VerificationRepository,
    fetch_decision_rows_ro,
    fetch_history_blob_raw,
    fetch_history_location_status,
)

VERIFICATION_RECOVERY_HINT = (
    "Сохраните повреждённый verification.sqlite3 отдельно и восстановите журнал оценок."
)


class VerificationLedgerRefusal(MemoryRefusal):
    """Типизированный отказ при повреждённом или неконсистентном verification.sqlite3."""

    def __init__(self, detail: str) -> None:
        super().__init__(RefusalCode.INDEX_UNREADABLE, detail=detail)


def compute_superseded_refs(rows: list[tuple[int, str, str, str]]) -> set[tuple[str, str]]:
    """Чистое правило: последнее решение по decision_id для (sha256, locator) == superseded."""
    latest: dict[tuple[str, str], tuple[int, Verdict]] = {}
    for decision_id, sha256, locator, raw_verdict in rows:
        try:
            verdict = Verdict(raw_verdict)
        except ValueError as exc:
            raise VerificationLedgerRefusal(
                f"неизвестный verdict={raw_verdict!r} в {VERIFICATION_DB_NAME}. "
                f"{VERIFICATION_RECOVERY_HINT}"
            ) from exc
        key = (sha256, locator)
        prev = latest.get(key)
        if prev is None or decision_id >= prev[0]:
            latest[key] = (decision_id, verdict)
    return {key for key, (_did, verdict) in latest.items() if verdict is Verdict.SUPERSEDED}


def resolve_superseded_refs(state_dir: Path) -> set[tuple[str, str]]:
    """Единая точка чтения устаревших (sha256, locator) из verification.sqlite3 (read-only)."""
    try:
        rows = fetch_decision_rows_ro(state_dir)
    except VerificationReadError as exc:
        raise VerificationLedgerRefusal(
            f"{VERIFICATION_DB_NAME} повреждён ({exc}). {VERIFICATION_RECOVERY_HINT}"
        ) from exc
    return compute_superseded_refs(rows)


def filter_superseded_rows(
    rows: list[dict[str, Any]],
    superseded: set[tuple[str, str]],
    *,
    sha_key: str,
    locator_key: str,
) -> list[dict[str, Any]]:
    """Чистая фильтрация строк по множеству устаревших (sha256, locator)."""
    if not superseded:
        return rows
    return [
        r
        for r in rows
        if (str(r.get(sha_key) or ""), str(r.get(locator_key) or "")) not in superseded
    ]


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_json_list(path: Path) -> list[Any]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"{path}: expected JSON array")
    return raw


def _resolve_history_db(state_dir: Path, history_dir: Path | None) -> Path:
    base = Path(history_dir) if history_dir is not None else Path(state_dir)
    return base / HISTORY_DB_NAME


def _decode_and_verify_blob(sha256: str, content_zlib: bytes, encoding: str) -> str:
    """Распаковка, проверка SHA-256 и декодирование blob вне слоя БД (C18)."""
    raw = zlib.decompress(content_zlib)
    actual = hashlib.sha256(raw).hexdigest()
    if actual != sha256:
        raise ValueError(f"SHA-256 mismatch for blob {sha256}: got {actual}")
    return raw.decode(encoding, errors="replace")


def _validate_against_history(
    item: VerificationInputItem, history_db: Path
) -> VerificationRejection | None:
    try:
        raw_entry = fetch_history_blob_raw(history_db, item.source_sha256)
    except FileNotFoundError as exc:
        return VerificationRejection(id=item.id, reason="history_error", detail=str(exc))
    if raw_entry is None:
        return VerificationRejection(
            id=item.id, reason="blob_not_found", detail=f"sha256={item.source_sha256}"
        )
    try:
        blob_text = _decode_and_verify_blob(item.source_sha256, raw_entry[0], raw_entry[1])
    except (ValueError, zlib.error) as exc:
        return VerificationRejection(id=item.id, reason="history_error", detail=str(exc))
    try:
        scoped = extract_line_slice(blob_text, item.locator)
    except ValueError as exc:
        return VerificationRejection(id=item.id, reason="bad_locator", detail=str(exc))
    if item.text not in scoped:
        return VerificationRejection(
            id=item.id,
            reason="text_not_in_slice",
            detail=f"{item.source_sha256[:12]}@{item.locator}",
        )
    return None


def _key_for_input(src: VerificationInputItem, rules_version: str, model: str) -> str:
    return compute_cache_key(
        source_sha256=src.source_sha256,
        locator=src.locator,
        text=src.text,
        rules_version=rules_version,
        model=model,
    )


def _save_rejection(
    repo: VerificationRepository,
    rejections: list[VerificationRejection],
    rej: VerificationRejection,
    now: str,
) -> None:
    rejections.append(rej)
    repo.record_error(item_id=rej.id, reason=rej.reason, detail=rej.detail, created_at=now)


def prepare_packet(
    *,
    state_dir: Path,
    input_path: Path,
    output_path: Path,
    history_dir: Path | None = None,
    rules_version: str = DEFAULT_RULES_VERSION,
    model: str = DEFAULT_MODEL_NAME,
) -> PrepareReport:
    repo = VerificationRepository(state_dir)
    repo.initialize()
    history_db = _resolve_history_db(state_dir, history_dir)
    raw_items = _load_json_list(input_path)
    now = _utc_now()
    packet: list[dict[str, str]] = []
    rejections: list[VerificationRejection] = []
    accepted = 0
    cache_hits = 0

    for idx, raw in enumerate(raw_items):
        try:
            item = VerificationInputItem.model_validate(raw)
        except ValidationError as exc:
            rid = str(raw.get("id", f"row-{idx}")) if isinstance(raw, dict) else f"row-{idx}"
            rej = VerificationRejection(
                id=rid, reason="invalid_input", detail=str(exc).splitlines()[0]
            )
            _save_rejection(repo, rejections, rej, now)
            continue
        rej = _validate_against_history(item, history_db)
        if rej is not None:
            _save_rejection(repo, rejections, rej, now)
            continue
        cache_key = _key_for_input(item, rules_version, model)
        repo.upsert_candidate(
            item_id=item.id,
            source_sha256=item.source_sha256,
            locator=item.locator,
            text=item.text,
            cache_key=cache_key,
            rules_version=rules_version,
            model=model,
            created_at=now,
        )
        if repo.has_cached(cache_key):
            cache_hits += 1
            continue
        packet.append(ModelPacketItem(id=item.id, text=item.text).model_dump())
        accepted += 1

    repo.bump_cache_hits(cache_hits)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
    return PrepareReport(
        accepted=accepted,
        cache_hits=cache_hits,
        rejected=len(rejections),
        packet_count=len(packet),
        output_path=str(output_path),
        rules_version=rules_version,
        model=model,
        rejections=tuple(rejections),
    )


def _index_valid_inputs(
    raw_items: list[Any],
) -> tuple[dict[str, VerificationInputItem], list[VerificationRejection]]:
    indexed: dict[str, VerificationInputItem] = {}
    dup_rejections: list[VerificationRejection] = []
    for raw in raw_items:
        try:
            item = VerificationInputItem.model_validate(raw)
        except ValidationError:
            continue
        if item.id in indexed:
            dup_rejections.append(
                VerificationRejection(
                    id=item.id,
                    reason="duplicate_input_id",
                    detail=f"дубликат id={item.id} во входном файле",
                )
            )
            continue
        indexed[item.id] = item
    return indexed, dup_rejections


def _check_prepared_and_cache(
    repo: VerificationRepository,
    ans: ModelAnswerItem,
    src: VerificationInputItem,
    cache_key: str,
) -> tuple[bool, VerificationRejection | None]:
    """Проверяет соответствие подготовленному кандидату и целостность кэша.

    Возвращает (is_cached_hit, rejection).
    """
    cand = repo.get_candidate(ans.id)
    if cand is None or (
        str(cand["cache_key"]) != cache_key
        or str(cand["source_sha256"]) != src.source_sha256
        or str(cand["locator"]) != src.locator
        or str(cand["text"]) != src.text
    ):
        return False, VerificationRejection(
            id=ans.id,
            reason="not_prepared",
            detail=f"кандидат id={ans.id} не найден или не совпадает с prepare",
        )
    cached = repo.get_verification_by_key(cache_key)
    if cached is not None:
        if (
            str(cached["source_sha256"]) != src.source_sha256
            or str(cached["locator"]) != src.locator
            or str(cached["text"]) != src.text
        ):
            return False, VerificationRejection(
                id=ans.id,
                reason="cache_tamper",
                detail=f"несовпадение текста/источника в кэше для id={ans.id}",
            )
        return True, None
    return False, None


def _validate_single_answer(
    idx: int,
    raw: Any,
    inputs: dict[str, VerificationInputItem],
    seen_ids: set[str],
) -> tuple[ModelAnswerItem, VerificationInputItem] | VerificationRejection:
    rid = str(raw.get("id", f"row-{idx}")) if isinstance(raw, dict) else f"row-{idx}"
    try:
        ans = ModelAnswerItem.model_validate(raw)
    except ValidationError as exc:
        return VerificationRejection(
            id=rid, reason="invalid_answer", detail=str(exc).splitlines()[0]
        )
    if ans.id not in inputs:
        return VerificationRejection(
            id=ans.id, reason="unknown_id", detail=f"id={ans.id} отсутствует во входном пакете"
        )
    if ans.id in seen_ids:
        return VerificationRejection(
            id=ans.id, reason="duplicate_id", detail=f"повторный ответ для id={ans.id}"
        )
    seen_ids.add(ans.id)
    src = inputs[ans.id]
    if ans.quote and ans.quote not in src.text:
        return VerificationRejection(
            id=ans.id, reason="quote_mismatch", detail="цитата не является точной подстрокой text"
        )
    return ans, src


def ingest_answers(
    *,
    state_dir: Path,
    input_path: Path,
    answers_path: Path,
    rules_version: str = DEFAULT_RULES_VERSION,
    model: str = DEFAULT_MODEL_NAME,
) -> IngestReport:
    repo = VerificationRepository(state_dir)
    repo.initialize()
    inputs, dup_rejections = _index_valid_inputs(_load_json_list(input_path))
    raw_answers = _load_json_list(answers_path)
    now = _utc_now()
    seen_ids: set[str] = set()
    rejections: list[VerificationRejection] = []
    for dup_rej in dup_rejections:
        _save_rejection(repo, rejections, dup_rej, now)
    accepted = 0
    skipped_cached = 0

    for idx, raw in enumerate(raw_answers):
        outcome = _validate_single_answer(idx, raw, inputs, seen_ids)
        if isinstance(outcome, VerificationRejection):
            _save_rejection(repo, rejections, outcome, now)
            continue
        ans, src = outcome
        cache_key = _key_for_input(src, rules_version, model)
        is_cached, check_rej = _check_prepared_and_cache(repo, ans, src, cache_key)
        if check_rej is not None:
            _save_rejection(repo, rejections, check_rej, now)
            continue
        if is_cached:
            skipped_cached += 1
            continue
        repo.save_verification(
            cache_key=cache_key,
            item_id=ans.id,
            source_sha256=src.source_sha256,
            locator=src.locator,
            text=src.text,
            label=ans.label.value,
            quote=ans.quote,
            rules_version=rules_version,
            model=model,
            verified_at=now,
        )
        accepted += 1

    for item_id, src in inputs.items():
        if item_id in seen_ids:
            continue
        cache_key = _key_for_input(src, rules_version, model)
        if not repo.has_cached(cache_key):
            _save_rejection(
                repo,
                rejections,
                VerificationRejection(
                    id=item_id,
                    reason="missing_answer",
                    detail=f"нет ответа модели для id={item_id}",
                ),
                now,
            )

    return IngestReport(
        accepted=accepted,
        rejected=len(rejections),
        skipped_cached=skipped_cached,
        rules_version=rules_version,
        model=model,
        rejections=tuple(rejections),
    )


def _verify_history_basis(item_id: str, ver: dict[str, Any], history_db: Path) -> None:
    item = VerificationInputItem(
        id=item_id,
        source_sha256=str(ver["source_sha256"]),
        locator=str(ver["locator"]),
        text=str(ver["text"]),
    )
    rej = _validate_against_history(item, history_db)
    if rej is not None:
        raise ValueError(f"основание не прошло проверку: {rej.reason}: {rej.detail}")


def _validate_verified_decision(
    item_id: str,
    ver: dict[str, Any],
    history_db: Path,
) -> None:
    if str(ver["label"]) == VerificationLabel.OTHER.value:
        raise ValueError(f"нельзя подтвердить запись id={item_id} с label=other")
    if not str(ver["quote"]).strip():
        raise ValueError(f"нельзя подтвердить запись id={item_id} с пустой цитатой")
    if not history_db.is_file():
        raise ValueError(f"history.sqlite3 обязательна для verdict=verified: {history_db}")
    _verify_history_basis(item_id, ver, history_db)
    loc_status = fetch_history_location_status(history_db, str(ver["source_sha256"]))
    if loc_status is None:
        raise ValueError(
            f"таблица locations отсутствует в history.sqlite3: {history_db}"
        )
    if not loc_status:
        raise ValueError(
            f"blob {str(ver['source_sha256'])[:12]} не активен в locations"
        )


def decide_candidate(
    *,
    state_dir: Path,
    item_id: str,
    author: str,
    reason: str,
    verdict: str,
    history_dir: Path | None = None,
    cache_key: str = "",
) -> DecisionRecord:
    clean_author = author.strip()
    clean_reason = reason.strip()
    if not clean_author:
        raise ValueError("author must be non-empty")
    if not clean_reason:
        raise ValueError("reason must be non-empty")
    verdict_enum = Verdict(verdict)
    repo = VerificationRepository(state_dir)
    repo.initialize()
    ver = (
        repo.get_verification_by_key(cache_key)
        if cache_key
        else repo.get_latest_verification(item_id)
    )
    if ver is None or str(ver["item_id"]) != item_id:
        raise ValueError(f"не найдена проверенная запись для id={item_id}")
    cand = repo.get_candidate(item_id)
    if cand is not None and str(cand["cache_key"]) != str(ver["cache_key"]):
        raise ValueError(f"запись id={item_id} устарела относительно текущего кандидата")
    history_db = _resolve_history_db(state_dir, history_dir)
    if verdict_enum is Verdict.VERIFIED:
        _validate_verified_decision(item_id, ver, history_db)
    elif history_db.is_file():
        _verify_history_basis(item_id, ver, history_db)
    return repo.append_decision(
        item_id=item_id,
        cache_key=str(ver["cache_key"]),
        source_sha256=str(ver["source_sha256"]),
        locator=str(ver["locator"]),
        verdict=verdict_enum,
        author=clean_author,
        reason=clean_reason,
        created_at=_utc_now(),
    )


def export_decisions_json(state_dir: Path, output_path: Path | None = None) -> list[dict[str, Any]]:
    """Выгружает журнал решений (строго по совпадающему cache_key версии)."""
    repo = VerificationRepository(state_dir)
    repo.initialize()
    rows = repo.export_decisions()
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return rows


def build_report(state_dir: Path) -> VerificationReport:
    repo = VerificationRepository(state_dir)
    repo.initialize()
    stats = repo.fetch_stats()
    return VerificationReport(**stats, answer_schema=generate_answer_json_schema())


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="research_memory.verification",
        description="Детерминированный пакет проверки кандидатов (gf#944)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prepare", help="Проверить вход и сформировать пакет {id, text}.")
    p_prep.add_argument("--state-dir", required=True, type=Path)
    p_prep.add_argument("--history-dir", type=Path, default=None)
    p_prep.add_argument("--input", required=True, type=Path)
    p_prep.add_argument("--output", required=True, type=Path)
    p_prep.add_argument("--rules-version", default=DEFAULT_RULES_VERSION)
    p_prep.add_argument("--model", default=DEFAULT_MODEL_NAME)

    p_ing = sub.add_parser("ingest", help="Проверить и закэшировать ответы модели.")
    p_ing.add_argument("--state-dir", required=True, type=Path)
    p_ing.add_argument("--input", required=True, type=Path)
    p_ing.add_argument("--answers", required=True, type=Path)
    p_ing.add_argument("--rules-version", default=DEFAULT_RULES_VERSION)
    p_ing.add_argument("--model", default=DEFAULT_MODEL_NAME)

    p_rep = sub.add_parser("report", help="Отчёт по проверкам, ошибкам, кэшу и решениям.")
    p_rep.add_argument("--state-dir", required=True, type=Path)

    p_dec = sub.add_parser("decide", help="Записать неизменяемое решение по кандидату.")
    p_dec.add_argument("--state-dir", required=True, type=Path)
    p_dec.add_argument("--history-dir", type=Path, default=None)
    p_dec.add_argument("--id", required=True, dest="item_id")
    p_dec.add_argument("--author", required=True)
    p_dec.add_argument("--reason", required=True)
    p_dec.add_argument("--verdict", required=True, choices=[v.value for v in Verdict])
    p_dec.add_argument("--cache-key", default="")

    p_decs = sub.add_parser(
        "decisions",
        help="Выгрузить журнал решений (id, sha, locator, quote, label, author, reason, verdict).",
    )
    p_decs.add_argument("--state-dir", required=True, type=Path)
    p_decs.add_argument("--output", type=Path, default=None)

    sub.add_parser("instruction", help="Вывести инструкцию GLM из Pydantic-схемы.")
    return parser


def _dispatch(args: argparse.Namespace) -> Any:
    if args.command == "prepare":
        return prepare_packet(
            state_dir=args.state_dir,
            history_dir=args.history_dir,
            input_path=args.input,
            output_path=args.output,
            rules_version=args.rules_version,
            model=args.model,
        )
    if args.command == "ingest":
        return ingest_answers(
            state_dir=args.state_dir,
            input_path=args.input,
            answers_path=args.answers,
            rules_version=args.rules_version,
            model=args.model,
        )
    if args.command == "report":
        return build_report(args.state_dir)
    if args.command == "decide":
        return decide_candidate(
            state_dir=args.state_dir,
            history_dir=args.history_dir,
            item_id=args.item_id,
            author=args.author,
            reason=args.reason,
            verdict=args.verdict,
            cache_key=args.cache_key,
        )
    return None


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "instruction":
        print(generate_glm_instruction())
        return 0
    if args.command == "decisions":
        rows = export_decisions_json(args.state_dir, args.output)
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    try:
        model_obj = _dispatch(args)
        if model_obj is None:
            return 2
        print(json.dumps(model_obj.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return 0
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

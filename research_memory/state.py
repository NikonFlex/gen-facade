"""Машина состояний попытки исследования с единственным писателем (без SQL)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from research_memory.generated.enums import ActorRole, RefusalCode, RunState
from research_memory.generated.payload_models import ResultPayload
from research_memory.generated.prompts import REFUSAL_MESSAGES
from research_memory.generated.transitions import (
    RUN_TRANSITIONS,
    TransitionEdge,
)
from research_memory.models import RunRecord
from research_memory.repository import LedgerRepository, row_to_run

if TYPE_CHECKING:
    from research_memory.store import MemoryStore

_SECRET_PATTERNS = (
    re.compile(r"(?i)(token|api[_-]?key|secret|password)\s*[=:]\s*['\"]?[^\s'\"]+"),
    re.compile(r"\b(?:ghp|gho|ghs|sk|pk)_[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"(?i)Bearer\s+[A-Za-z0-9._\-]{10,}"),
)


def redact_secrets(text: str) -> str:
    cleaned = text
    for pat in _SECRET_PATTERNS:
        cleaned = pat.sub("[REDACTED]", cleaned)
    return cleaned


def redact_json_value(value: Any) -> Any:
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, list):
        return [redact_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(k): redact_json_value(v) for k, v in value.items()}
    return value


class MemoryRefusal(RuntimeError):
    """Типизированный отказ подсистемы research_memory."""

    def __init__(
        self,
        code: RefusalCode,
        *,
        detail: str = "",
        details: dict[str, Any] | None = None,
    ) -> None:
        base = REFUSAL_MESSAGES[code]
        self.code = code
        self.message = f"{base} ({detail})" if detail else base
        self.details = dict(details or {})
        super().__init__(self.message)


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _find_edge(from_state: RunState, to_state: RunState) -> TransitionEdge | None:
    for edge in RUN_TRANSITIONS:
        if edge.from_state is from_state and edge.to_state is to_state:
            return edge
    return None


def _validate_completion(payload: dict[str, Any]) -> dict[str, Any]:
    raw = payload.get("result") if isinstance(payload.get("result"), dict) else payload
    if not isinstance(raw, dict):
        raise MemoryRefusal(RefusalCode.MISSING_RESULT_FIELDS, detail="result must be object")
    try:
        validated = ResultPayload.model_validate(raw)
    except ValidationError as exc:
        raise MemoryRefusal(
            RefusalCode.MISSING_RESULT_FIELDS, detail=str(exc).splitlines()[0]
        ) from exc
    return redact_json_value(validated.model_dump())


def _validate_failure(payload: dict[str, Any]) -> tuple[str, str | None]:
    reason = redact_secrets(str(payload.get("reason", "")).strip())
    if not reason:
        raise MemoryRefusal(
            RefusalCode.PROTOCOL_INVALID,
            detail="failure/abort reason must be non-empty",
        )
    raw_code = payload.get("refusal_code")
    refusal_code = str(RefusalCode(str(raw_code))) if raw_code else None
    return reason, refusal_code


def _build_transition_draft(
    row: dict[str, Any],
    *,
    run_id: str,
    to_state: RunState,
    validated_result: dict[str, Any] | None,
    failure_reason: str,
    now: str,
) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    question = str(row.get("question", ""))
    method = str(row.get("method", ""))
    draft_id = f"draft-{run_id}"
    if to_state is RunState.COMPLETED and validated_result is not None:
        meas_txt = json.dumps(validated_result.get("measurements", {}), ensure_ascii=False)
        concl = str(validated_result.get("conclusion", ""))
        lims = "; ".join(str(x) for x in validated_result.get("limitations", []))
        body = f"{question} | {concl} {meas_txt}"[:800]
        trigger = lims or "требуется проверка и подтверждение результата"
    else:
        body = f"{question} | Сбой/прерывание (не опровержение): {failure_reason}"[:800]
        trigger = "прерванная или неуспешная попытка"
    title = f"Черновик {run_id}: {method}"
    rec_row = (
        draft_id, "experiment", "candidate", "candidate", "unspecified",
        title, body, "architecture", f"runs/{run_id}", "run",
        method or "unspecified", trigger, 1, now, now,
    )
    ver_row = (draft_id, 1, "candidate", body, f"runs/{run_id}", "run", "", now)
    return rec_row, ver_row


def _is_idempotent_completion(existing_json: str | None, candidate: dict[str, Any]) -> bool:
    if not existing_json:
        return False
    return existing_json == json.dumps(candidate, ensure_ascii=False, sort_keys=True)


def _decide_transition(
    row: dict[str, Any] | None,
    *,
    run_id: str,
    to_state: RunState,
    actor: ActorRole,
    payload: dict[str, Any],
    now: str,
) -> dict[str, Any]:
    if row is None:
        raise MemoryRefusal(RefusalCode.RUN_NOT_FOUND, detail=run_id)
    current = RunState(str(row["state"]))
    if current is RunState.COMPLETED and to_state is RunState.COMPLETED:
        validated = _validate_completion(payload)
        if _is_idempotent_completion(row["result_json"], validated):
            return {"noop": True}
        raise MemoryRefusal(
            RefusalCode.INVALID_TRANSITION,
            detail="completed run already has a different result",
        )
    edge = _find_edge(current, to_state)
    if edge is None or edge.owner is not actor:
        raise MemoryRefusal(
            RefusalCode.INVALID_TRANSITION,
            detail=f"{current.value} -> {to_state.value} ({actor.value})",
        )
    result_json = row["result_json"]
    failure_reason = str(row["failure_reason"])
    refusal_code = row["refusal_code"]
    validated_result: dict[str, Any] | None = None
    if to_state is RunState.COMPLETED:
        validated_result = _validate_completion(payload)
        result_json = json.dumps(validated_result, ensure_ascii=False, sort_keys=True)
    else:
        failure_reason, refusal_code = _validate_failure(payload)
    safe_event_payload = redact_json_value(payload)
    draft_rec, draft_ver = _build_transition_draft(
        row,
        run_id=run_id,
        to_state=to_state,
        validated_result=validated_result,
        failure_reason=failure_reason,
        now=now,
    )
    return {
        "noop": False,
        "update_params": (
            to_state.value,
            result_json,
            failure_reason,
            refusal_code,
            now,
            run_id,
        ),
        "event_params": (
            run_id,
            current.value,
            to_state.value,
            edge.event,
            actor.value,
            json.dumps(safe_event_payload, ensure_ascii=False, sort_keys=True),
            now,
        ),
        "draft_record_params": draft_rec,
        "draft_version_params": draft_ver,
    }


def advance_run(
    *,
    store: MemoryStore,
    run_id: str,
    to_state: RunState,
    actor: ActorRole,
    payload: dict[str, Any],
) -> RunRecord:
    """Единственная функция записи состояния попытки (`runs.state`)."""
    now = utc_now()
    repo = LedgerRepository(store)
    return repo.transition_run_atomic(
        run_id=run_id,
        apply_fn=lambda row: _decide_transition(
            row, run_id=run_id, to_state=to_state, actor=actor, payload=payload, now=now
        ),
    )


__all__ = ["MemoryRefusal", "advance_run", "row_to_run", "utc_now"]

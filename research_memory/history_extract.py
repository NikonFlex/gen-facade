"""Детерминированное локальное извлечение кандидатов и проверка оснований (gf#944)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from research_memory.generated.enums import EvidenceClass, EvidenceScope, RecordKind, Verdict
from research_memory.history_models import (
    BlobExtractionResult,
    EvidenceCheckResult,
    HistoryCard,
)
from research_memory.text import classify_topic, extract_metadata

_NUMBER_RE = re.compile(r"(?<!\w)[−\-+]?\d+(?:[.,]\d+)?%?")
_CSV_NEWLINE_RE = re.compile(r"\r\n|\r|\n")
_NUMBER_UNIT_RE = re.compile(
    r"(?<!\w)([−\-+]?\d+(?:[.,]\d+)?)\s*"
    r"(п\.п\.|мс/дом|мс|см|мм|м|с|px|%|mb|gb|kb|fgw|ms)(?![a-zA-Zа-яА-ЯёЁ])",
    re.IGNORECASE,
)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_TABLE_SEP_RE = re.compile(r"^\|?[\s:|\-]+\|?$")
_BUDGET_COL_RE = re.compile(r"^(?:n|бюджет|budget|attempts|попыт)", re.IGNORECASE)
_METHOD_COL_RE = re.compile(r"(?:метод|method|вариант|подход|контроль)", re.IGNORECASE)
_EXTERNAL_MARKERS = (
    "papers.md",
    "literature",
    "gost-",
    "layoutdm",
    "buildingnet",
    "resplan",
    "external",
    "внешн",
    "статья",
    "публикац",
    "интернет",
)
_REAL_NEGATION_RE = re.compile(
    r"(?:не\s+проверен|без\s+реальн|нет\s+реальн|на\s+реальн\w*\s+домах\s+не)",
    re.IGNORECASE,
)
_REVIEW_MARKERS = (
    "не проверен",
    "неизвестно",
    "не установлен",
    "противореч",
    "опроверг",
    "тупик",
    "ошибка",
    "сбой",
    "расхожден",
)


@dataclass
class _ExtractCtx:
    path: str
    full_text: str
    lines: list[str]
    sha256: str
    topic: str
    parsed_json: Any = None
    max_cards: int | None = None
    truncated: bool = False


def _card_id(sha256: str, locator: str, kind: str, title: str) -> str:
    seed = f"{sha256}:{locator}:{kind}:{title}".encode()
    return f"hc-{hashlib.sha1(seed, usedforsecurity=False).hexdigest()[:14]}"


def _norm_num(raw: str) -> str:
    return raw.replace("−", "-").replace(",", ".").rstrip("%").lstrip("+")


def _extract_numbers(text: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(_norm_num(m.group(0)) for m in _NUMBER_RE.finditer(text)))


def _extract_measurements(text: str) -> tuple[tuple[str, str], ...]:
    pairs = [
        (_norm_num(m.group(1)), m.group(2).lower()) for m in _NUMBER_UNIT_RE.finditer(text)
    ]
    return tuple(dict.fromkeys(pairs))


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _split_csv_physical_lines(text: str) -> list[str]:
    """Разбивает физические строки строго по CR/LF/CRLF, как csv.reader(newline='')."""
    parts = _CSV_NEWLINE_RE.split(text)
    if parts and parts[-1] == "":
        parts.pop()
    return parts


def _slice_lines(lines: list[str], raw_range: str) -> str | None:
    parts = raw_range.split("-", 1)
    try:
        start = int(parts[0])
        end = int(parts[1]) if len(parts) == 2 else start
    except ValueError:
        return None
    if start < 1 or end < start or end > len(lines):
        return None
    return "\n".join(lines[start - 1 : end])


def _resolve_json_node(root: Any, pointer: str) -> tuple[bool, Any]:
    if pointer in ("", "/"):
        return True, root
    node = root
    for token in pointer.lstrip("/").split("/"):
        key = token.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and key in node:
            node = node[key]
        elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
            node = node[int(key)]
        else:
            return False, None
    return True, node


def _check_quote(
    *,
    lines: list[str],
    parsed_json: Any,
    has_json: bool,
    full_text: str,
    locator: str,
    quote: str,
) -> bool:
    if not quote.strip():
        return False
    if locator.startswith("line:"):
        scoped = _slice_lines(lines, locator[5:])
        return scoped is not None and quote in scoped
    if locator.startswith("row:"):
        scoped = _slice_lines(lines, locator[4:])
        return scoped is not None and quote in scoped
    if locator.startswith("json:"):
        if not has_json:
            try:
                parsed_json = json.loads(full_text)
            except json.JSONDecodeError:
                return False
        found, node = _resolve_json_node(parsed_json, locator[5:])
        return found and quote == _canonical_json(node)
    return False


def _extract_quote_evidence(
    quote: str, quote_cells: list[str] | tuple[str, ...] | None
) -> tuple[tuple[str, ...], tuple[tuple[str, str], ...]]:
    if quote_cells is None:
        return _extract_numbers(quote), _extract_measurements(quote)
    nums = tuple(dict.fromkeys(n for c in quote_cells for n in _extract_numbers(c)))
    meas = tuple(dict.fromkeys(p for c in quote_cells for p in _extract_measurements(c)))
    return nums, meas


def verify_card_evidence(
    *,
    full_text: str,
    locator: str,
    quote: str,
    claim_text: str,
    context_text: str = "",
    quote_cells: list[str] | tuple[str, ...] | None = None,
    lines: list[str] | None = None,
    parsed_json: Any = None,
    has_json: bool = False,
) -> EvidenceCheckResult:
    """Проверяет точную цитату по локатору (для JSON — по значению указателя), числа и единицы."""
    issues: list[str] = []
    if lines is not None:
        use_lines = lines
    elif quote_cells is not None or locator.startswith("row:"):
        use_lines = _split_csv_physical_lines(full_text)
    else:
        use_lines = full_text.splitlines()
    quote_ok = _check_quote(
        lines=use_lines,
        parsed_json=parsed_json,
        has_json=has_json,
        full_text=full_text,
        locator=locator,
        quote=quote,
    )
    if not quote_ok:
        issues.append("quote_not_found")
    quote_nums, quote_meas = _extract_quote_evidence(quote, quote_cells)
    if quote_ok:
        allowed_nums = set(quote_nums) | set(_extract_numbers(context_text))
        allowed_meas = set(quote_meas) | set(_extract_measurements(context_text))
        issues.extend(
            f"number_mismatch:{n}" for n in _extract_numbers(claim_text) if n not in allowed_nums
        )
        issues.extend(
            f"unit_mismatch:{n}:{u}"
            for n, u in _extract_measurements(claim_text)
            if (n, u) not in allowed_meas
        )
    low = f"{claim_text} {quote}".lower()
    if any(marker in low for marker in _REVIEW_MARKERS):
        issues.append("needs_review")
    if "противореч" in low or "опроверг" in low:
        issues.append("contradiction_marker")
    all_units = tuple(dict.fromkeys(u for _n, u in quote_meas))
    return EvidenceCheckResult(
        quote_verified=quote_ok,
        numbers=quote_nums,
        units=all_units,
        issues=tuple(dict.fromkeys(issues)),
    )


def _infer_scope(path: str, text: str) -> EvidenceScope:
    low = f"{path} {text}".lower()
    if any(m in low for m in _EXTERNAL_MARKERS):
        return EvidenceScope.LITERATURE
    if _REAL_NEGATION_RE.search(low):
        return EvidenceScope.UNSPECIFIED
    if "реальн" in low or "buildingnet" in low:
        return EvidenceScope.REAL
    if "синтет" in low or "resplan" in low:
        return EvidenceScope.SYNTHETIC
    return EvidenceScope.UNSPECIFIED


def _infer_evidence_class(path: str, text: str) -> EvidenceClass:
    low = f"{path} {text}".lower()
    if "рекоменд" in low or any(m in path.lower() for m in ("papers.md", "literature", "gost-")):
        return EvidenceClass.RECOMMENDATION
    if "ошибк" in low or "сбой" in low or "тупик" in low:
        return EvidenceClass.ERROR_RECORD
    return EvidenceClass.CANDIDATE


def _infer_kind(text: str, default: RecordKind = RecordKind.CLAIM) -> RecordKind:
    low = text.lower()
    if "?" in text or "вопрос" in low:
        return RecordKind.QUESTION
    if "решени" in low or "принят" in low:
        return RecordKind.DECISION
    if "опыт" in low or "эксперимент" in low or "прогон" in low:
        return RecordKind.EXPERIMENT
    if "гипотез" in low:
        return RecordKind.HYPOTHESIS
    return default


def _append_card(
    cards: list[HistoryCard],
    ctx: _ExtractCtx,
    *,
    kind: RecordKind,
    title: str,
    body: str,
    locator: str,
    quote: str,
    context_text: str = "",
    quote_cells: list[str] | tuple[str, ...] | None = None,
    extra: dict[str, Any] | None = None,
) -> bool:
    if ctx.max_cards is not None and len(cards) >= ctx.max_cards:
        ctx.truncated = True
        return False
    check = verify_card_evidence(
        full_text=ctx.full_text,
        locator=locator,
        quote=quote,
        claim_text=body,
        context_text=context_text,
        quote_cells=quote_cells,
        lines=ctx.lines,
        parsed_json=ctx.parsed_json,
        has_json=ctx.parsed_json is not None,
    )
    conditions, outcome, limitations = extract_metadata(ctx.path, body)
    scope = _infer_scope(ctx.path, f"{title} {body}")
    cards.append(
        HistoryCard(
            card_id=_card_id(ctx.sha256, locator, kind.value, title),
            sha256=ctx.sha256,
            kind=kind,
            verdict=Verdict.CANDIDATE,
            evidence_class=_infer_evidence_class(ctx.path, f"{title} {body}"),
            evidence_scope=scope,
            topic=ctx.topic,
            title=title[:180],
            body=body,
            locator=locator,
            quote=quote,
            quote_verified=check.quote_verified,
            numbers=check.numbers,
            units=check.units,
            issues=check.issues,
            conditions=conditions,
            outcome=outcome,
            limitations=limitations,
            applicability=scope.value,
            extra=dict(extra or {}),
        )
    )
    return True


def _split_row_cells(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _extract_budget_comparisons(
    cards: list[HistoryCard],
    ctx: _ExtractCtx,
    headers: list[str],
    header_line: str,
    rows: list[tuple[int, str, list[str]]],
) -> bool:
    budget_idx = next((i for i, h in enumerate(headers) if _BUDGET_COL_RE.search(h)), None)
    method_idx = next((i for i, h in enumerate(headers) if _METHOD_COL_RE.search(h)), None)
    if budget_idx is None or method_idx is None:
        return False
    metric_indices = [i for i in range(len(headers)) if i not in (budget_idx, method_idx)]
    if not metric_indices:
        return False
    groups: dict[str, list[tuple[int, str, list[str]]]] = defaultdict(list)
    for item in rows:
        if len(item[2]) > max(budget_idx, method_idx):
            groups[item[2][budget_idx]].append(item)
    emitted = False
    for budget_val, group in groups.items():
        if len(group) < 2:
            continue
        emitted = True
        start_ln, end_ln = group[0][0], group[-1][0]
        quote = "\n".join(ctx.lines[start_ln - 1 : end_ln])
        summaries = [
            f"{cells[method_idx]}: "
            + ", ".join(f"{headers[i]}={cells[i]}" for i in metric_indices if i < len(cells))
            for _ln, _txt, cells in group
        ]
        body = f"Бюджет {headers[budget_idx]}={budget_val}. " + " | ".join(summaries)
        if not _append_card(
            cards,
            ctx,
            kind=RecordKind.EXPERIMENT,
            title=f"Сравнение методов при {headers[budget_idx]}={budget_val}",
            body=body,
            locator=f"line:{start_ln}-{end_ln}",
            quote=quote,
            context_text=header_line,
            extra={"comparison_type": "budget_method", "budget": budget_val},
        ):
            break
    return emitted


def _extract_md_table(
    cards: list[HistoryCard],
    ctx: _ExtractCtx,
    heading: str,
    table_lines: list[tuple[int, str]],
) -> None:
    if len(table_lines) < 3 or not _TABLE_SEP_RE.match(table_lines[1][1].strip()):
        return
    header_line = table_lines[0][1]
    headers = _split_row_cells(header_line)
    rows = [(ln, txt, _split_row_cells(txt)) for ln, txt in table_lines[2:]]
    if _extract_budget_comparisons(cards, ctx, headers, header_line, rows):
        return
    for ln, raw_line, cells in rows:
        pairs = ", ".join(f"{h}={c}" for h, c in zip(headers, cells, strict=False))
        title = f"{heading}: строка {ln}" if heading else f"Таблица: строка {ln}"
        if not _append_card(
            cards,
            ctx,
            kind=RecordKind.CLAIM,
            title=title,
            body=pairs,
            locator=f"line:{ln}-{ln}",
            quote=raw_line,
            context_text=header_line,
            extra={"table_headers": headers},
        ):
            return


def _flush_para(
    cards: list[HistoryCard], ctx: _ExtractCtx, heading: str, para: list[tuple[int, str]]
) -> None:
    if not para:
        return
    start_ln, end_ln = para[0][0], para[-1][0]
    raw = "\n".join(line for _, line in para).strip()
    if len(raw) < 12:
        para.clear()
        return
    _append_card(
        cards,
        ctx,
        kind=_infer_kind(raw),
        title=heading or raw[:80],
        body=raw,
        locator=f"line:{start_ln}-{end_ln}",
        quote=raw,
        extra={"heading": heading},
    )
    para.clear()


def _extract_markdown(ctx: _ExtractCtx) -> list[HistoryCard]:
    cards: list[HistoryCard] = []
    heading = Path(ctx.path).stem
    para: list[tuple[int, str]] = []
    table: list[tuple[int, str]] = []

    def flush_table() -> None:
        if table:
            _extract_md_table(cards, ctx, heading, table)
            table.clear()

    for ln, line in enumerate(ctx.lines, start=1):
        if ctx.truncated:
            break
        stripped = line.strip()
        if stripped.startswith("<a "):
            continue
        hm = _HEADING_RE.match(stripped)
        if hm:
            flush_table()
            _flush_para(cards, ctx, heading, para)
            heading = hm.group(2).strip()
            continue
        if stripped.startswith("|") and "|" in stripped[1:]:
            _flush_para(cards, ctx, heading, para)
            table.append((ln, line))
            continue
        flush_table()
        if not stripped:
            _flush_para(cards, ctx, heading, para)
            continue
        if _LIST_ITEM_RE.match(line):
            _flush_para(cards, ctx, heading, para)
        para.append((ln, line))
    flush_table()
    _flush_para(cards, ctx, heading, para)
    return cards


def _esc_ptr(key: str) -> str:
    return key.replace("~", "~0").replace("/", "~1")


def _emit_json_leaf(
    cards: list[HistoryCard], ctx: _ExtractCtx, ptr: str, value: Any, kind: RecordKind
) -> None:
    quote = _canonical_json(value)
    _append_card(
        cards,
        ctx,
        kind=kind,
        title=f"{Path(ctx.path).name}:{ptr}",
        body=f"{ptr} = {quote}",
        locator=f"json:{ptr}",
        quote=quote,
        context_text=ptr,
    )


def _walk_json_dict(
    cards: list[HistoryCard], ctx: _ExtractCtx, ptr: str, value: dict[str, Any]
) -> None:
    if ptr == "":
        for key, child in value.items():
            if key == "means" and isinstance(child, dict):
                _extract_json_means(cards, ctx, child)
                continue
            _walk_json_value(cards, ctx, f"/{_esc_ptr(str(key))}", child)
        return
    quote = _canonical_json(value)
    has_nested = any(isinstance(v, (dict, list)) for v in value.values())
    if not has_nested and len(quote) <= 600:
        _emit_json_leaf(cards, ctx, ptr, value, RecordKind.EXPERIMENT)
        return
    for key, child in value.items():
        _walk_json_value(cards, ctx, f"{ptr}/{_esc_ptr(str(key))}", child)


def _walk_json_value(cards: list[HistoryCard], ctx: _ExtractCtx, ptr: str, value: Any) -> None:
    if ctx.truncated:
        return
    if isinstance(value, dict):
        _walk_json_dict(cards, ctx, ptr, value)
        return
    if isinstance(value, list):
        for idx, item in enumerate(value):
            _walk_json_value(cards, ctx, f"{ptr}/{idx}", item)
        return
    _emit_json_leaf(cards, ctx, ptr, value, RecordKind.CLAIM)


def _extract_json_means(cards: list[HistoryCard], ctx: _ExtractCtx, means: dict[str, Any]) -> None:
    for budget, methods in means.items():
        if not isinstance(methods, dict):
            continue
        ptr = f"/means/{_esc_ptr(str(budget))}"
        quote = _canonical_json(methods)
        if not _append_card(
            cards,
            ctx,
            kind=RecordKind.EXPERIMENT,
            title=f"Сводка измерений при N={budget}",
            body=f"Бюджет {budget}: {quote}",
            locator=f"json:{ptr}",
            quote=quote,
            context_text=ptr,
            extra={"comparison_type": "json_budget", "budget": str(budget)},
        ):
            return


def _extract_json(ctx: _ExtractCtx) -> tuple[list[HistoryCard], str | None]:
    try:
        data = json.loads(ctx.full_text)
    except json.JSONDecodeError as exc:
        return [], f"json_decode_error:{exc.msg}@line:{exc.lineno}"
    ctx.parsed_json = data
    cards: list[HistoryCard] = []
    if isinstance(data, (dict, list)):
        _walk_json_value(cards, ctx, "", data)
    else:
        _emit_json_leaf(cards, ctx, "/", data, RecordKind.CLAIM)
    return cards, None


def _extract_delimited(ctx: _ExtractCtx, delimiter: str) -> list[HistoryCard]:
    reader = csv.reader(io.StringIO(ctx.full_text, newline=""), delimiter=delimiter)
    try:
        headers = [h.strip() for h in next(reader)]
    except StopIteration:
        return []
    header_ctx = delimiter.join(headers)
    prev_line = reader.line_num
    row_num = 1
    cards: list[HistoryCard] = []
    for cells in reader:
        start_ln = prev_line + 1
        end_ln = reader.line_num
        prev_line = end_ln
        row_num += 1
        if not any(c.strip() for c in cells):
            continue
        raw_span = "\n".join(ctx.lines[start_ln - 1 : end_ln])
        locator = f"row:{start_ln}" if start_ln == end_ln else f"line:{start_ln}-{end_ln}"
        pairs = ", ".join(f"{h}={c.strip()}" for h, c in zip(headers, cells, strict=False))
        if not _append_card(
            cards,
            ctx,
            kind=RecordKind.CLAIM,
            title=f"{Path(ctx.path).name}: строка {row_num}",
            body=pairs,
            locator=locator,
            quote=raw_span,
            context_text=header_ctx,
            quote_cells=cells,
            extra={"table_headers": headers, "row_num": row_num},
        ):
            break
    return cards


def extract_from_blob(
    path: str,
    text: str,
    sha256: str,
    *,
    max_cards_per_blob: int | None = None,
) -> BlobExtractionResult:
    """Извлекает все карточки-кандидаты из одного содержимого без тихих усечений."""
    if not text.strip():
        return BlobExtractionResult(
            sha256=sha256, status="no_research_content", reason="empty_content"
        )
    suffix = Path(path).suffix.lower()
    ctx = _ExtractCtx(
        path=path,
        full_text=text,
        lines=_split_csv_physical_lines(text) if suffix in (".csv", ".tsv") else text.splitlines(),
        sha256=sha256,
        topic=classify_topic(path, text),
        max_cards=max_cards_per_blob,
    )
    if suffix == ".json":
        cards, err = _extract_json(ctx)
        if err is not None:
            return BlobExtractionResult(
                sha256=sha256, status="error", reason="parse_error", error_detail=err
            )
    elif suffix == ".tsv":
        cards = _extract_delimited(ctx, "\t")
    elif suffix == ".csv":
        cards = _extract_delimited(ctx, ",")
    else:
        cards = _extract_markdown(ctx)
    if ctx.truncated:
        return BlobExtractionResult(
            sha256=sha256,
            status="partial",
            cards=tuple(cards),
            reason="truncated_limit",
            error_detail=f"max_cards_per_blob={max_cards_per_blob}",
        )
    if not cards:
        return BlobExtractionResult(
            sha256=sha256, status="no_research_content", reason="no_extractable_units"
        )
    return BlobExtractionResult(
        sha256=sha256, status="extracted", cards=tuple(cards), reason="ok"
    )

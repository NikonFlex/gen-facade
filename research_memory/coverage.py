"""Переносимый реестр разбора утверждений и CLI (check/delta/show) без SQLite (gf#944)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from research_memory.coverage_models import (
    DEFAULT_EXPECTED_COUNT,
    DEFAULT_REGISTRY_REL,
    CoverageCheckReport,
    CoverageDeltaStats,
    CoverageItem,
    CoveragePartView,
    CoverageShowResult,
    TopicCoverageStats,
    is_safe_rel_path,
    part_id_for,
)
from research_memory.verification_models import VerificationInputItem, extract_line_slice


def _resolve_registry(repo_root: Path, registry: Path | None) -> Path:
    if registry is None:
        return Path(repo_root) / DEFAULT_REGISTRY_REL
    return Path(registry)


def _read_jsonl_items(registry_path: Path) -> list[CoverageItem]:
    if not registry_path.is_file():
        return []
    items: list[CoverageItem] = []
    for raw_line in registry_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        items.append(CoverageItem.model_validate_json(stripped))
    return items


def load_coverage(repo_root: Path, registry: Path | None = None) -> list[CoverageItem]:
    """Читает реестр coverage.jsonl строго по схеме без проверки исходников на диске."""
    return _read_jsonl_items(_resolve_registry(Path(repo_root), registry))


def _resolve_safe_no_symlink(
    root: Path, rel_path: str, label: str
) -> tuple[Path | None, str | None]:
    """Проверяет отсутствие симлинков в файле и всех родительских каталогах внутри repo_root."""
    if not is_safe_rel_path(rel_path):
        return None, f"{label}: небезопасный путь {rel_path}"
    cur = root
    for segment in [p for p in rel_path.split("/") if p]:
        cur = cur / segment
        if cur.is_symlink():
            return None, f"{label}: симлинк запрещён: {rel_path}"
    resolved = cur.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return None, f"{label}: путь выходит за пределы repo_root: {rel_path}"
    return resolved, None


_FileCache = dict[str, tuple[str, str] | str]


def _load_source_cached(
    root: Path, item: CoverageItem, file_cache: _FileCache | None
) -> tuple[tuple[str, str] | None, str | None]:
    if file_cache is not None and item.path in file_cache:
        cached = file_cache[item.path]
        return (None, cached) if isinstance(cached, str) else (cached, None)
    resolved, path_err = _resolve_safe_no_symlink(root, item.path, item.id)
    if path_err is not None or resolved is None:
        if file_cache is not None:
            file_cache[item.path] = path_err or f"{item.id}: небезопасный путь {item.path}"
        return None, path_err
    if not resolved.is_file():
        err = f"{item.id}: файл не найден: {item.path}"
        if file_cache is not None:
            file_cache[item.path] = err
        return None, err
    raw = resolved.read_bytes()
    pair = (hashlib.sha256(raw).hexdigest(), raw.decode("utf-8", errors="replace"))
    if file_cache is not None:
        file_cache[item.path] = pair
    return pair, None


def _read_verified_slice(
    repo_root: Path, item: CoverageItem, file_cache: _FileCache | None = None
) -> tuple[str | None, str | None]:
    """Читает исходник внутри repo_root, сверяет SHA-256 и возвращает точный фрагмент."""
    root = Path(repo_root).resolve()
    pair, load_err = _load_source_cached(root, item, file_cache)
    if load_err is not None or pair is None:
        return None, load_err
    actual_sha, text = pair
    if actual_sha != item.source_sha256:
        return (
            None,
            f"{item.id}: несовпадение SHA-256 для {item.path} "
            f"(ожидалось {item.source_sha256[:12]}, получено {actual_sha[:12]})",
        )
    try:
        sliced = extract_line_slice(text, item.locator)
    except ValueError as exc:
        return None, f"{item.id}: неверный диапазон {item.locator}: {exc}"
    if not sliced.strip():
        return None, f"{item.id}: пустая цитата по адресу {item.path}@{item.locator}"
    return sliced, None


def _validate_part_refs(root: Path, item: CoverageItem) -> list[str]:
    errors: list[str] = []
    for idx, part in enumerate(item.parts):
        for ref in part.refs:
            resolved, ref_err = _resolve_safe_no_symlink(root, ref, f"{item.id}#p{idx} ref")
            if ref_err is not None or resolved is None:
                errors.append(ref_err or f"{item.id}#p{idx}: небезопасная ссылка {ref}")
            elif not resolved.is_file():
                errors.append(f"{item.id}#p{idx}: файл ссылки не найден: {ref}")
    return errors


def _validate_parts(item: CoverageItem, sliced: str) -> list[str]:
    errors: list[str] = []
    if item.stage == "pending" and item.parts:
        errors.append(f"{item.id}: stage=pending не должен содержать parts")
        return errors
    prev_end = 0
    total_len = len(sliced)
    for idx, part in enumerate(item.parts):
        if part.end <= prev_end:
            errors.append(
                f"{item.id}#p{idx}: end={part.end} должен быть строго больше {prev_end}"
            )
            return errors
        if part.end > total_len:
            errors.append(
                f"{item.id}#p{idx}: end={part.end} выходит за длину фрагмента {total_len}"
            )
            return errors
        if not sliced[prev_end : part.end].strip():
            errors.append(f"{item.id}#p{idx}: пробельная или пустая часть")
        prev_end = part.end
    if item.stage == "full":
        if not item.parts or prev_end != total_len:
            errors.append(
                f"{item.id}: stage=full не покрывает текст полностью "
                f"(gap: покрыто {prev_end} из {total_len})"
            )
    elif item.stage == "partial" and not item.parts:
        errors.append(f"{item.id}: stage=partial требует хотя бы одну часть")
    return errors


def _validate_raw_rows(
    registry_path: Path,
) -> tuple[list[CoverageItem], list[str]]:
    if not registry_path.is_file():
        return [], [f"реестр не найден: {registry_path}"]
    items: list[CoverageItem] = []
    errors: list[str] = []
    for lineno, raw_line in enumerate(
        registry_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            items.append(CoverageItem.model_validate_json(stripped))
        except ValidationError as exc:
            details = "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
            )
            errors.append(f"{registry_path}:{lineno}: ошибка схемы: {details}")
    return items, errors


def _build_topic_stats(
    by_topic_items: dict[str, int],
    by_topic_stage: dict[str, Counter[str]],
    by_topic_verdict: dict[str, Counter[str]],
    by_topic_gaps: dict[str, Counter[str]],
) -> dict[str, TopicCoverageStats]:
    out: dict[str, TopicCoverageStats] = {}
    for topic in sorted(by_topic_items):
        stages = dict(sorted(by_topic_stage[topic].items()))
        verdicts = dict(sorted(by_topic_verdict[topic].items()))
        gaps = dict(sorted(by_topic_gaps[topic].items()))
        if stages.get("pending", 0) or stages.get("partial", 0):
            next_step = "добить неполные и ожидающие фрагменты"
        elif verdicts.get("insufficient", 0):
            next_step = "добрать недостающие основания"
        else:
            next_step = "готово"
        out[topic] = TopicCoverageStats(
            items=by_topic_items[topic],
            by_stage=stages,
            by_verdict=verdicts,
            gap_reasons=gaps,
            next_step=next_step,
        )
    return out


def _verify_registry_lock(reg_path: Path) -> str | None:
    lock_path = reg_path.parent / "coverage.sha256"
    if not lock_path.is_file():
        return f"отсутствует файл привязки coverage.sha256: {lock_path}"
    expected = lock_path.read_text(encoding="utf-8").strip()
    if len(expected) != 64:
        return f"некорректный формат coverage.sha256: {lock_path}"
    actual = hashlib.sha256(reg_path.read_bytes()).hexdigest()
    if actual != expected:
        return (
            f"несовпадение coverage.sha256 для {reg_path.name} "
            f"(ожидалось {expected[:12]}, получено {actual[:12]})"
        )
    return None


def _assert_optional_registry_lock(repo_root: Path, registry: Path | None) -> None:
    reg_path = _resolve_registry(Path(repo_root), registry)
    lock_path = reg_path.parent / "coverage.sha256"
    if not lock_path.is_file() or not reg_path.is_file():
        return
    lock_err = _verify_registry_lock(reg_path)
    if lock_err is not None:
        raise ValueError(lock_err)


def _check_single_item(
    root: Path,
    item: CoverageItem,
    *,
    require_full: bool,
    seen_ids: set[str],
    seen_addrs: set[tuple[str, str]],
    file_cache: _FileCache,
) -> tuple[list[str], list[str]]:
    """Проверяет одну запись реестра; возвращает (errors, gap_codes)."""
    errs: list[str] = []
    gaps: list[str] = []
    if item.id in seen_ids:
        errs.append(f"{item.id}: дубликат id")
    seen_ids.add(item.id)
    addr = (item.source_sha256, item.locator)
    if addr in seen_addrs:
        errs.append(f"{item.id}: дубликат адреса {item.source_sha256[:12]}@{item.locator}")
    seen_addrs.add(addr)
    if item.stage != "full":
        gaps.append(f"stage:{item.stage}")
        if require_full:
            errs.append(f"{item.id}: stage={item.stage} запрещён при --require-full")
    sliced, slice_err = _read_verified_slice(root, item, file_cache)
    if slice_err is not None or sliced is None:
        errs.append(slice_err or f"{item.id}: не удалось прочитать фрагмент")
        gaps.append("source_error")
    else:
        part_errs = _validate_parts(item, sliced)
        errs.extend(part_errs)
        if part_errs:
            gaps.append("parts_error")
    if require_full:
        ref_errs = _validate_part_refs(root, item)
        errs.extend(ref_errs)
        if ref_errs:
            gaps.append("ref_error")
    return errs, gaps


def check_coverage(
    repo_root: Path,
    registry: Path | None = None,
    expected_count: int = DEFAULT_EXPECTED_COUNT,
    *,
    require_full: bool = False,
) -> CoverageCheckReport:
    """Проверяет полноту, SHA-256, диапазоны, ссылки и части реестра coverage.jsonl."""
    root = Path(repo_root).resolve()
    reg_path = _resolve_registry(root, registry)
    items, errors = _validate_raw_rows(reg_path)
    if require_full and reg_path.is_file():
        lock_err = _verify_registry_lock(reg_path)
        if lock_err is not None:
            errors.append(lock_err)

    seen_ids: set[str] = set()
    seen_addrs: set[tuple[str, str]] = set()
    file_cache: _FileCache = {}
    stage_cnt: Counter[str] = Counter()
    verdict_cnt: Counter[str] = Counter()
    gap_cnt: Counter[str] = Counter()
    t_items: Counter[str] = Counter()
    t_stage: dict[str, Counter[str]] = {}
    t_verdict: dict[str, Counter[str]] = {}
    t_gaps: dict[str, Counter[str]] = {}

    for item in items:
        stage_cnt[item.stage] += 1
        t_items[item.topic] += 1
        ts = t_stage.setdefault(item.topic, Counter())
        tv = t_verdict.setdefault(item.topic, Counter())
        tg = t_gaps.setdefault(item.topic, Counter())
        ts[item.stage] += 1
        item_errs, item_gaps = _check_single_item(
            root,
            item,
            require_full=require_full,
            seen_ids=seen_ids,
            seen_addrs=seen_addrs,
            file_cache=file_cache,
        )
        errors.extend(item_errs)
        for g in item_gaps:
            gap_cnt[g] += 1
            tg[g] += 1
        for part in item.parts:
            verdict_cnt[part.verdict] += 1
            tv[part.verdict] += 1
            if part.verdict == "insufficient":
                gap_cnt["verdict:insufficient"] += 1
                tg["verdict:insufficient"] += 1

    if len(items) != expected_count:
        errors.append(
            f"несовпадение количества записей: получено {len(items)}, ожидалось {expected_count}"
        )

    return CoverageCheckReport(
        ok=len(errors) == 0,
        total=len(items),
        expected_count=expected_count,
        registry_path=str(reg_path),
        by_stage=dict(sorted(stage_cnt.items())),
        by_verdict=dict(sorted(verdict_cnt.items())),
        by_topic=_build_topic_stats(dict(t_items), t_stage, t_verdict, t_gaps),
        gap_reasons=dict(sorted(gap_cnt.items())),
        errors=tuple(errors),
    )


def _compute_delta_from_entries(
    *,
    repo_root: Path,
    entries: list[VerificationInputItem],
    output_path: Path,
    registry: Path | None = None,
) -> CoverageDeltaStats:
    reg_items = load_coverage(repo_root, registry)
    by_addr: dict[tuple[str, str], CoverageItem] = {
        (it.source_sha256, it.locator): it for it in reg_items
    }
    ids_in_reg = {it.id for it in reg_items}

    input_addrs: set[tuple[str, str]] = set()
    queue: list[dict[str, str]] = []
    skipped_full = 0
    new_cnt = 0
    changed_cnt = 0
    incomplete_cnt = 0

    for entry in entries:
        addr = (entry.source_sha256, entry.locator)
        input_addrs.add(addr)
        existing = by_addr.get(addr)
        if existing is not None:
            if existing.stage == "full":
                skipped_full += 1
                continue
            incomplete_cnt += 1
        elif entry.id in ids_in_reg:
            changed_cnt += 1
        else:
            new_cnt += 1
        queue.append(entry.model_dump(mode="json"))

    removed_cnt = sum(1 for addr in by_addr if addr not in input_addrs)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(queue, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return CoverageDeltaStats(
        input_total=len(entries),
        registry_total=len(reg_items),
        skipped_full=skipped_full,
        new=new_cnt,
        changed=changed_cnt,
        incomplete=incomplete_cnt,
        removed=removed_cnt,
        stale_not_carried=removed_cnt,
        output_count=len(queue),
        output_path=str(output_path),
    )


def compute_delta(
    *,
    repo_root: Path,
    input_path: Path,
    output_path: Path,
    registry: Path | None = None,
) -> CoverageDeltaStats:
    """Строит очередь только новых, изменённых и неполных записей; stale не переносит."""
    _assert_optional_registry_lock(repo_root, registry)
    raw_input = json.loads(Path(input_path).read_text(encoding="utf-8"))
    if not isinstance(raw_input, list):
        raise ValueError(f"{input_path}: ожидается JSON-массив")
    entries = [VerificationInputItem.model_validate(raw) for raw in raw_input]
    return _compute_delta_from_entries(
        repo_root=repo_root, entries=entries, output_path=output_path, registry=registry
    )


def sync_coverage(
    *,
    repo_root: Path,
    state_dir: Path,
    output_path: Path,
    registry: Path | None = None,
) -> CoverageDeltaStats:
    """Читает весь export_verification_queue без усечения и выгружает новый остаток."""
    _assert_optional_registry_lock(repo_root, registry)
    from research_memory.consolidate import export_verification_queue

    limit = 1024
    while True:
        exported = export_verification_queue(Path(state_dir), limit=limit)
        if len(exported) < limit:
            break
        limit *= 2
    return _compute_delta_from_entries(
        repo_root=repo_root, entries=exported, output_path=output_path, registry=registry
    )


def show_coverage_entry(
    repo_root: Path, target_id: str, registry: Path | None = None
) -> CoverageShowResult | CoveragePartView:
    """Показывает запись целиком или одну часть (cc-...#pN) с проверенной цитатой."""
    base_id, sep, part_suffix = target_id.partition("#p")
    items = load_coverage(repo_root, registry)
    match = next((it for it in items if it.id == base_id), None)
    if match is None:
        raise ValueError(f"запись не найдена: {target_id}")
    sliced, err = _read_verified_slice(repo_root, match)
    if err is not None or sliced is None:
        raise ValueError(err or f"ошибка чтения исходника для {target_id}")
    part_errs = _validate_parts(match, sliced)
    if part_errs:
        raise ValueError("; ".join(part_errs))

    views: list[CoveragePartView] = []
    start = 0
    for idx, part in enumerate(match.parts):
        views.append(
            CoveragePartView(
                part_id=part_id_for(match.id, idx),
                item_id=match.id,
                path=match.path,
                source_sha256=match.source_sha256,
                locator=match.locator,
                start=start,
                end=part.end,
                verdict=part.verdict,
                reason=part.reason,
                refs=part.refs,
                quote=sliced[start : part.end],
            )
        )
        start = part.end

    if sep:
        try:
            wanted = int(part_suffix)
        except ValueError as exc:
            raise ValueError(f"недопустимый id части: {target_id}") from exc
        if wanted < 0 or wanted >= len(views):
            raise ValueError(f"часть не найдена: {target_id}")
        return views[wanted]

    return CoverageShowResult(
        id=match.id,
        path=match.path,
        topic=match.topic,
        source_sha256=match.source_sha256,
        locator=match.locator,
        stage=match.stage,
        text_length=len(sliced),
        parts=tuple(views),
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m research_memory.coverage",
        description="Переносимый реестр разбора утверждений (gf#944)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_chk = sub.add_parser("check", help="Проверить реестр coverage.jsonl по оригиналам.")
    p_chk.add_argument("--repo-root", type=Path, default=Path("."))
    p_chk.add_argument("--registry", type=Path, default=None)
    p_chk.add_argument("--expected-count", type=int, default=DEFAULT_EXPECTED_COUNT)
    p_chk.add_argument("--require-full", action="store_true")

    p_del = sub.add_parser("delta", help="Сформировать очередь новых/изменённых/неполных записей.")
    p_del.add_argument("--repo-root", type=Path, default=Path("."))
    p_del.add_argument("--registry", type=Path, default=None)
    p_del.add_argument("--input", required=True, type=Path)
    p_del.add_argument("--output", required=True, type=Path)

    p_syn = sub.add_parser(
        "sync", help="Выгрузить весь консолидированный остаток без моделей."
    )
    p_syn.add_argument("--repo-root", type=Path, default=Path("."))
    p_syn.add_argument("--registry", type=Path, default=None)
    p_syn.add_argument("--state-dir", required=True, type=Path)
    p_syn.add_argument("--output", required=True, type=Path)

    p_shw = sub.add_parser("show", help="Показать запись или часть (cc-...#pN) с точной цитатой.")
    p_shw.add_argument("--repo-root", type=Path, default=Path("."))
    p_shw.add_argument("--registry", type=Path, default=None)
    p_shw.add_argument("--id", required=True, dest="target_id")
    return parser


def _print_json(model_obj: Any) -> None:
    print(json.dumps(model_obj.model_dump(mode="json"), ensure_ascii=False, indent=2,
                     sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    ns = parser.parse_args(argv)
    cmd = ns.command
    try:
        if cmd == "check":
            report = check_coverage(
                ns.repo_root,
                ns.registry,
                expected_count=ns.expected_count,
                require_full=ns.require_full,
            )
            _print_json(report)
            return 0 if report.ok else 1
        if cmd in ("delta", "sync"):
            stats = (
                compute_delta(
                    repo_root=ns.repo_root,
                    input_path=ns.input,
                    output_path=ns.output,
                    registry=ns.registry,
                )
                if cmd == "delta"
                else sync_coverage(
                    repo_root=ns.repo_root,
                    state_dir=ns.state_dir,
                    output_path=ns.output,
                    registry=ns.registry,
                )
            )
            _print_json(stats)
            return 0
        if cmd == "show":
            _print_json(show_coverage_entry(ns.repo_root, ns.target_id, ns.registry))
            return 0
    except (FileNotFoundError, ValueError, ValidationError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

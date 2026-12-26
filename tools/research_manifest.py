"""Сборка и read-only валидация docs/research/manifest.json (gf#865).

    python3 tools/research_manifest.py --check [--root PATH]
    python3 tools/research_manifest.py --build [--root PATH]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # pragma: no cover
    sys.path.insert(0, str(ROOT))

RESEARCH_REL = Path("docs/research")
MANIFEST_NAME = "manifest.json"
BASELINE_SHA = "4c930ba636c64595d09418e3643daa7db1e3c654"
ARCHIVE_SHA = "017035208482ac937755172219b8610e345d2a58"
SCENARIO_INDEX_NAME = "lume-v2-scenario-index.json"
SCENARIO_INDEX_SHA = "762962d6c3eb4a78863194bdf196d7045669ed84792535df3ffd96e001338f94"

ANCHOR_RE = re.compile(r'^<a id="(src-[a-zа-яё0-9]+(?:-[a-zа-яё0-9]+)*)"></a>$')
HEADING_RE = re.compile(r"^(#{1,6}) (.+)$")
FENCE_RE = re.compile(r"^(`{3,}|~{3,})")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
DOC_PATH_RE = r"^docs/research/[A-Za-z0-9][A-Za-z0-9._-]*\.(md|tsv|json)$"
SHA_RE = r"^[a-f0-9]{64}$"
ID_RE = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
POINTER_RE = r"^(?:/(?:[^~/]|~[01])*)*$"
URL_RE = re.compile(r"^https://\S+$")

TSV_KEYS = {"styles-24x183.tsv": "item", "style-wave.tsv": "profile"}
TSV_SHAPES = {
    "styles-24x183.tsv": (27, 183),
    "style-literature.tsv": (14, 24),
    "style-wave.tsv": (14, 24),
    "evidence-sources.tsv": (5, 239),
    "mode2-openings.tsv": (7, 577),
}
STYLES_COUNTS = {"E": 99, "V": 11, "H": 57, "?": 4225}
STYLES_HEADER = ["item", "label", "G", *(str(i) for i in range(1, 25))]


class DocType(StrEnum):
    """Тип документа в реестре docs/research/manifest.json."""

    EMPIRICAL_STUDY = "empirical_study"
    CATALOG_TSV = "catalog_tsv"
    MIGRATION_INDEX = "migration_index"
    EXTERNAL_NORM = "external_norm"
    EXTERNAL_PAPER = "external_paper"


class EvidenceClass(StrEnum):
    """Класс доказательности документа."""

    PROVEN_FACT = "proven_fact"
    ENGINEERING_DECISION = "engineering_decision"
    HYPOTHESIS = "hypothesis"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HeadingSection(_Strict):
    heading: str = Field(min_length=1)
    level: int = Field(ge=1, le=6)
    anchor: str = Field(pattern=r"^#src-[a-zа-яё0-9]+(?:-[a-zа-яё0-9]+)*$")
    sha256: str = Field(pattern=SHA_RE)


class TableSections(_Strict):
    columns: list[str] = Field(min_length=1)
    key: str = Field(min_length=1)
    row_ids: list[str] = Field(min_length=1)


class JsonSections(_Strict):
    pointers: list[str] = Field(min_length=1)


class NormExternal(_Strict):
    title: str = Field(min_length=1)
    designation: str = Field(min_length=1)
    order: str = Field(min_length=1)
    effective: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    amendments: list[str]
    locator: str = Field(min_length=1)
    urls: list[str] = Field(min_length=1)


class PaperExternal(_Strict):
    title: str = Field(min_length=1)
    authors: list[str] = Field(min_length=1)
    doi: str = Field(pattern=r"^10\.\d{4,9}/\S+$")
    arxiv: str | None = Field(default=None, pattern=r"^\d{4}\.\d{4,5}v[1-9]\d*$")
    locator: str = Field(min_length=1)
    urls: list[str] = Field(min_length=1)


class DocumentRecord(_Strict):
    id: str = Field(pattern=ID_RE)
    path: str = Field(pattern=DOC_PATH_RE)
    doc_type: DocType
    version: str = Field(pattern=r"\S")
    size_bytes: int = Field(ge=1)
    sha256: str = Field(pattern=SHA_RE)
    origin_ref: str = Field(pattern=r"\S")
    origin_commit: str | None = Field(default=None, pattern=r"^[a-f0-9]{40}$")
    source_path: str | None = None
    origin_sha256: str | None = Field(default=None, pattern=SHA_RE)
    sections: list[HeadingSection] | TableSections | JsonSections
    evidence_class: EvidenceClass
    related_ids: list[str]
    external: NormExternal | PaperExternal | None = None


class ResearchManifest(_Strict):
    schema_version: int
    baseline: str
    archive: str
    documents: list[DocumentRecord] = Field(min_length=1)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _toggle_fence(current: str | None, char: str) -> str | None:
    return char if current is None else (None if current == char else current)


def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"повторный ключ JSON: {key}")
        out[key] = value
    return out


def _reject_constant(token: str) -> Any:
    raise ValueError(f"недопустимая константа JSON: {token}")


def _load_json_strict(path: Path) -> Any:
    raw = path.read_text(encoding="utf-8")
    return json.loads(raw, object_pairs_hook=_reject_dup_keys, parse_constant=_reject_constant)


def _extract_anchor(lines: list[str], heading_idx: int, name: str) -> str:
    if heading_idx < 2 or lines[heading_idx - 1].rstrip("\r\n") != "":
        raise ValueError(f"{name}:{heading_idx + 1}: заголовок без <a id='src-...'>")
    match = ANCHOR_RE.match(lines[heading_idx - 2].rstrip("\r\n"))
    if match is None:
        raise ValueError(f"{name}:{heading_idx - 1}: некорректный якорь")
    return f"#{match.group(1)}"


def _scan_md_headers(lines: list[str], offsets: list[int], name: str) -> list[dict[str, Any]]:
    fence: str | None = None
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, raw_line in enumerate(lines):
        line = raw_line.rstrip("\r\n")
        if match := FENCE_RE.match(line):
            fence = _toggle_fence(fence, match.group(1)[0])
            continue
        if fence is not None:
            continue
        if anchor_only := ANCHOR_RE.match(line):
            anchor = f"#{anchor_only.group(1)}"
            if anchor in seen:
                raise ValueError(f"{name}:{idx + 1}: дубликат якоря {anchor}")
            seen.add(anchor)
        if heading := HEADING_RE.match(line):
            anchor = _extract_anchor(lines, idx, name)
            found.append({
                "anchor": anchor, "anchor_offset": offsets[idx - 2],
                "heading_offset": offsets[idx], "level": len(heading.group(1)),
                "heading": heading.group(2),
            })
    return found


def scan_markdown(path: Path) -> list[dict[str, Any]]:
    """Разбирает явные якоря <a id='src-...'></a> и ATX-заголовки вне fenced code."""
    raw = path.read_bytes()
    lines = raw.decode("utf-8").splitlines(keepends=True)
    offsets: list[int] = []
    pos = 0
    for line in lines:
        offsets.append(pos)
        pos += len(line.encode("utf-8"))
    headers = _scan_md_headers(lines, offsets, path.name)
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(headers):
        end = headers[idx + 1]["anchor_offset"] if idx + 1 < len(headers) else len(raw)
        out.append({
            "anchor": item["anchor"], "level": item["level"],
            "heading": item["heading"], "sha256": _sha256(raw[item["heading_offset"]:end]),
        })
    return out


def _read_tsv(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t", quoting=csv.QUOTE_NONE)
        header = next(reader, None)
        if not header:
            raise ValueError(f"{path.name}: пустая шапка TSV")
        return header, list(reader)


def scan_tsv(path: Path, key_col: str) -> dict[str, Any]:
    """Разбирает TSV и проверяет ширину строк и уникальность ключей."""
    header, rows = _read_tsv(path)
    key_idx = header.index(key_col)
    if any(len(row) != len(header) for row in rows):
        raise ValueError(f"{path.name}: разная ширина строк TSV")
    row_ids = [row[key_idx] for row in rows]
    if any(not rid for rid in row_ids) or len(row_ids) != len(set(row_ids)):
        raise ValueError(f"{path.name}: пустой или повторяющийся ключ {key_col}")
    return {"columns": header, "key": key_col, "row_ids": row_ids}


def _escape_ptr(segment: str) -> str:
    return segment.replace("~", "~0").replace("/", "~1")


def resolve_pointer(doc: Any, pointer: str) -> Any:
    """Разрешает JSON Pointer (RFC 6901) внутри объекта."""
    if not re.match(POINTER_RE, pointer):
        raise ValueError(f"некорректный JSON Pointer: {pointer!r}")
    node = doc
    for raw_part in pointer.split("/")[1:]:
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            raise ValueError(f"JSON Pointer не найден: {pointer}")
    return node


def scan_json_pointers(path: Path) -> dict[str, Any]:
    """Собирает разрешённые JSON Pointer первого уровня (и сценарии для индекса)."""
    data = _load_json_strict(path)
    pointers = [f"/{_escape_ptr(k)}" for k in sorted(data)]
    if path.name == SCENARIO_INDEX_NAME:
        pointers.extend(f"/scenarios/{idx}" for idx in range(len(data["scenarios"])))
    return {"pointers": pointers}


def _strip_code_lines(path: Path) -> list[str]:
    fence: str | None = None
    out: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := FENCE_RE.match(line):
            fence = _toggle_fence(fence, match.group(1)[0])
            continue
        if fence is None:
            out.append(INLINE_CODE_RE.sub("", line))
    return out


def _check_links(path: Path, docs_by_name: dict[str, DocumentRecord]) -> None:
    for line in _strip_code_lines(path):
        for target in LINK_RE.findall(line):
            if target.startswith(("https://", "http://")):
                continue
            name, _, frag = target.partition("#")
            dest = path if not name else path.parent / name
            if not dest.is_file() or dest.name not in docs_by_name:
                raise ValueError(f"{path.name}: битая локальная ссылка {target}")
            if frag:
                _check_fragment(dest, frag, docs_by_name[dest.name], path.name)


def _check_fragment(dest: Path, frag: str, record: DocumentRecord, src: str) -> None:
    if isinstance(record.sections, list):
        anchors = {sec.anchor for sec in record.sections}
        if f"#{frag}" not in anchors:
            raise ValueError(f"{src}: нет якоря #{frag} в {dest.name}")
    elif isinstance(record.sections, TableSections):
        if frag not in record.sections.row_ids:
            raise ValueError(f"{src}: нет строки #{frag} в {dest.name}")


def _check_tsv_semantics(path: Path) -> None:
    header, rows = _read_tsv(path)
    exp_cols, exp_rows = TSV_SHAPES[path.name]
    if len(header) != exp_cols or len(rows) != exp_rows:
        raise ValueError(f"{path.name}: форма {len(rows)}x{len(header)} != {exp_rows}x{exp_cols}")
    if path.name != "styles-24x183.tsv":
        return
    if header != STYLES_HEADER or [r[0] for r in rows] != [str(i) for i in range(1, 184)]:
        raise ValueError(f"{path.name}: нарушена шапка или порядок item")
    counts = Counter(cell for row in rows for cell in row[3:])
    if dict(counts) != STYLES_COUNTS:
        raise ValueError(f"{path.name}: счётчики ячеек {dict(counts)} != {STYLES_COUNTS}")
    without_ev = sum(1 for row in rows if not {"E", "V"}.intersection(row[3:]))
    if without_ev != 120:
        raise ValueError(f"{path.name}: строк без E/V {without_ev} != 120")


def _check_external(doc: DocumentRecord) -> None:
    is_norm = doc.doc_type is DocType.EXTERNAL_NORM
    is_paper = doc.doc_type is DocType.EXTERNAL_PAPER
    if is_norm or is_paper:
        if doc.external is None:
            raise ValueError(f"{doc.path}: нет блока external")
        if any(not URL_RE.match(url) for url in doc.external.urls):
            raise ValueError(f"{doc.path}: некорректный URL в external")
    elif doc.external is not None:
        raise ValueError(f"{doc.path}: лишний блок external")


def _check_disk_inventory(research_dir: Path, records: list[DocumentRecord]) -> None:
    disk_names: set[str] = set()
    for item in research_dir.rglob("*"):
        if item.is_symlink():
            raise ValueError(f"запрещён симлинк внутри docs/research: {item.name}")
        if item.is_file():
            disk_names.add(item.name)
    listed = {Path(doc.path).name for doc in records}
    expected = listed | {MANIFEST_NAME}
    if disk_names != expected:
        raise ValueError(f"расхождение состава docs/research: {disk_names ^ expected}")


def _check_ids_and_refs(records: list[DocumentRecord]) -> dict[str, DocumentRecord]:
    ids = [doc.id for doc in records]
    if ids != sorted(ids) or len(ids) != len(set(ids)):
        raise ValueError("идентификаторы документов не отсортированы или содержат дубли")
    paths = [doc.path for doc in records]
    if len(paths) != len(set(p.lower() for p in paths)):
        raise ValueError("дубликат пути документа в manifest.json")
    known = set(ids)
    for doc in records:
        if doc.id in doc.related_ids or any(rid not in known for rid in doc.related_ids):
            raise ValueError(f"{doc.id}: некорректный related_ids")
    return {Path(doc.path).name: doc for doc in records}


def _check_one_doc(root: Path, doc: DocumentRecord, by_name: dict[str, DocumentRecord]) -> None:
    path = root / doc.path
    raw = path.read_bytes()
    if len(raw) != doc.size_bytes or _sha256(raw) != doc.sha256:
        raise ValueError(f"{doc.path}: размер или SHA-256 не совпал")
    _check_external(doc)
    if path.suffix == ".md":
        if [s.model_dump() for s in doc.sections] != scan_markdown(path):
            raise ValueError(f"{doc.path}: секции или якоря не совпали")
        _check_links(path, by_name)
    elif path.suffix == ".tsv":
        key = TSV_KEYS.get(path.name, "id")
        if doc.sections.model_dump() != scan_tsv(path, key):
            raise ValueError(f"{doc.path}: структура TSV не совпала")
        _check_tsv_semantics(path)
    else:
        _check_json_doc(path, doc)


def _check_json_doc(path: Path, doc: DocumentRecord) -> None:
    data = _load_json_strict(path)
    if path.name == SCENARIO_INDEX_NAME and doc.sha256 != SCENARIO_INDEX_SHA:
        raise ValueError(f"{doc.path}: SHA-256 индекса сценариев не совпал")
    for pointer in doc.sections.pointers:
        resolve_pointer(data, pointer)


def validate_manifest(root: Path, manifest: ResearchManifest) -> int:
    """Проверяет весь реестр и возвращает число сверенных документов."""
    if manifest.schema_version != 1 or manifest.baseline != BASELINE_SHA:
        raise ValueError("неверные schema_version или baseline")
    if manifest.archive != ARCHIVE_SHA:
        raise ValueError("неверный archive")
    _check_disk_inventory(root / RESEARCH_REL, manifest.documents)
    by_name = _check_ids_and_refs(manifest.documents)
    for doc in manifest.documents:
        _check_one_doc(root, doc, by_name)
    return len(manifest.documents)


def _serialize(manifest: ResearchManifest) -> bytes:
    payload = manifest.model_dump(mode="json")
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    return (text + "\n").encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".manifest-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except OSError:  # pragma: no cover
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def build_manifest(root: Path) -> ResearchManifest:
    """Пересчитывает size_bytes, sha256 и sections из файлов и возвращает модель."""
    manifest_path = root / RESEARCH_REL / MANIFEST_NAME
    raw = _load_json_strict(manifest_path)
    docs: list[dict[str, Any]] = []
    for item in raw["documents"]:
        path = root / item["path"]
        data = path.read_bytes()
        entry = dict(item)
        entry["size_bytes"] = len(data)
        entry["sha256"] = _sha256(data)
        if path.suffix == ".md":
            entry["sections"] = scan_markdown(path)
        elif path.suffix == ".tsv":
            entry["sections"] = scan_tsv(path, TSV_KEYS.get(path.name, "id"))
        else:
            entry["sections"] = scan_json_pointers(path)
        docs.append(entry)
    raw["documents"] = sorted(docs, key=lambda d: d["id"])
    return ResearchManifest.model_validate(raw)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Манифест первоисточников LUME-2 (gf#865)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--build", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Точка входа CLI: 0 — успех, 1 — ошибка данных, 2 — неверные аргументы."""
    try:
        args = _parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    manifest_path = args.root / RESEARCH_REL / MANIFEST_NAME
    try:
        if args.build:
            built = build_manifest(args.root)
            count = validate_manifest(args.root, built)
            _atomic_write(manifest_path, _serialize(built))
        else:
            loaded = ResearchManifest.model_validate(_load_json_strict(manifest_path))
            count = validate_manifest(args.root, loaded)
    except (OSError, ValueError, KeyError, TypeError, ValidationError) as exc:
        print(f"gf865 manifest: {exc}", file=sys.stderr)
        return 1
    print(f"sha256 {count}/{count} (100%)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

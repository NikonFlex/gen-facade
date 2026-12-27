"""Сборка и read-only валидация docs/research/manifest.json (gf#865).

    python3 tools/research_manifest.py --check [--root PATH]
    python3 tools/research_manifest.py --build [--root PATH]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

_REPO = Path(__file__).resolve().parents[1]
if __package__ is None:  # pragma: no cover
    sys.path.insert(0, str(_REPO))

from tools.research_mode2 import (  # noqa: E402
    parse_cli,
    read_tsv_rows,
    verify_tsv_file,
    write_bytes_atomic,
)

RESEARCH_REL = Path("docs/research")
MANIFEST_NAME = "manifest.json"
MANIFEST_REL = (RESEARCH_REL / MANIFEST_NAME).as_posix()
BASELINE_SHA = "4c930ba636c64595d09418e3643daa7db1e3c654"
ARCHIVE_SHA = "017035208482ac937755172219b8610e345d2a58"
SCENARIO_INDEX_NAME = "lume-v2-scenario-index.json"
SCENARIO_INDEX_SHA = "762962d6c3eb4a78863194bdf196d7045669ed84792535df3ffd96e001338f94"
MODE2_TSV_NAME = "mode2-openings.tsv"
MODE2_ORIGIN_SHA = "9d3a1ec40663b53ad2d3f65fffdd02589caf33b2cfcd884cb747e603beeb835f"
STYLES_TSV_NAME = "styles-24x183.tsv"
EXPECTED_DOC_COUNT = 53
EXPECTED_IMPORTED_HEADINGS = 114
AUTHOR_NAMES = frozenset({"README.md", "mode2-method.md", "dp-smc-formalism.md"})
ARCHIVE_BYTE_IMPORTS = frozenset({
    "evidence-sources.tsv",
    "studio-37-results.json",
    "studio-37-strict.json",
    "style-literature.tsv",
    "style-wave.tsv",
    STYLES_TSV_NAME,
})
PILOT_VERSIONS = {"gf862": "gf862-2026-12-24", "gf863": "gf863-2026-12-24"}

ARCHIVE_MD_PINNED: dict[str, tuple[str, str, str]] = {
    "gf862-grid.md": (
        "docs/hybrid/gf862/grid.md",
        "31d715199bb54c77cde8a8969b453fd8d7d6bf2274c83ba84f2632805c6ed87d",
        "9c85ae012cda9c85b36abfb8cb32fd48ebb016c4ca450752e747dff4f999037f",
    ),
    "gf862-protocol.md": (
        "docs/hybrid/gf862/protocol.md",
        "a2d2969dcf619fd100c039c24264dd106c1c1704bd3c7c45aad6e04ad5a2a448",
        "77858bc6a81b7afd93a939772dcfa34d90a481235e0ab2ddd091a7e554d14dc6",
    ),
    "gf862-results.md": (
        "docs/hybrid/gf862/results.md",
        "61c762ca22137e278921d8c5419bef3ceaee6661ec08a141c9d8b72bc567a4bf",
        "77f8d98d62121f7795fb5db87b7f879f7732700adcf0bf0fe7c407334a7faf26",
    ),
    "gf863-metric-corrected-protocol.md": (
        "docs/hybrid/gf863/metric-corrected-protocol.md",
        "2ac185f96f18bd1d7611e8ecfeb1afc7e7f02d98ced796a763ddfd57fcd466fa",
        "d5a3f2389b77fd7ea063063ef1e812cdf06fd860fa83713f75a9c18a8fb4acc9",
    ),
    "gf863-protocol.md": (
        "docs/hybrid/gf863/protocol.md",
        "02ee0c8ff0181b76c6cd16f4bda1823d736266cbb2485dd3721617c78f234bd8",
        "a5257a3839ef6b0a75e54b58734523825b41abe119a9fa518bcc488b497c97df",
    ),
    "gf863-results.md": (
        "docs/hybrid/gf863/results.md",
        "2eab752c7e176f6baffea0011a99afcdbb887b398a5bec10e65d1bfe0d02eabd",
        "a156c7168f61abc2e897918104a8a147671cd6d7199b51244252612c9eedf76a",
    ),
    "physics.md": (
        "docs/hybrid/gf862/physics.md",
        "cec5cdf5e396fde53f4a8c176cac98a0d794f1a8a84b16dd758bd44bea85a454",
        "6aeff18858e872068b480fb2f0bd78481fab79d6256d29d82cc104c6721b8ed2",
    ),
    "studio-37-final.md": (
        "docs/hybrid/gf37/final.md",
        "b01adf43ce6bd462794718c3b996ee06473b1b6611dbca3b688bffbda8050a18",
        "f690e8705d6d05cfbc76c1d67eb0edde3807fe98d6a8455739f9f174a06b4a64",
    ),
    "studio-37-protocol.md": (
        "docs/hybrid/gf37/final-protocol.md",
        "98f0a31146f3174e90543ee6b33240718fcb3bbc154dbb73ee3aa9fcc43236f7",
        "2a6b2798bc88bf4cf5db02ab9814633702daaa174542b80a1b5ee8b8b68c2232",
    ),
    "style-literature.md": (
        "docs/hybrid/gf21/style-literature.md",
        "218eaab3221e0725a608a8f9b62d73e5d1d39b3b7ea096c78cde7c0bc18d3cc6",
        "0a8094f03561517894c62feabc61ca2de18f762b8973ee330c855e7035cc34be",
    ),
    "style-wave.md": (
        "docs/hybrid/gf32/style-wave.md",
        "03605bf42f83715b59b81cd833b737601a88e866c4a6adb4dad1e8e859440817",
        "ad27287f175aafae970ab8bcd65ca1fbffaa54f445942685ef1ec1e616d10d60",
    ),
    "styles.md": (
        "docs/hybrid/gf21/styles.md",
        "1795252956bc8a88573b6f007efbcad3d5e60600c7d4427013e9e26e5ee7ca8c",
        "1554706be8e58e9e5b8c06bc1448cf404995cd8d4f4fe17c43db03b926254310",
    ),
}
EXTERNAL_PINNED: dict[str, tuple[str, str]] = {
    "3dbag.md": ("external_paper", "PERS-88-3-2022"),
    "buildingnet.md": ("external_paper", "arXiv:2110.04955v1"),
    "gost-21-501-2018.md": ("external_norm", "2019-06-01 (приказ №1121-ст)"),
    "gost-r-21-101-2026.md": ("external_norm", "2026-04-01 (приказ №129-ст, поправка ИУС 11-2026)"),
    "layoutdm.md": ("external_paper", "arXiv:2303.08137v1"),
    "resplan.md": ("external_paper", "arXiv:2508.14006v2"),
    "sp-7-13130-2013.md": ("external_norm", "ред. 2025-07-01 (приказ МЧС №251)"),
    "twister.md": ("external_paper", "arXiv:2609.35609v1"),
}

RE_PATTERNS: dict[str, re.Pattern[str]] = {
    "anchor": re.compile(r'^<a id="(src-[a-zа-яё0-9]+(?:-[a-zа-яё0-9]+)*)"></a>$'),
    "atx": re.compile(r"^(#{1,6}) (.+)$"),
    "fence": re.compile(r"^(`{3,}|~{3,})"),
    "link": re.compile(r"\[[^\]]*\]\(([^)\s]+)\)"),
    "code": re.compile(r"`[^`\n]*`"),
    "url": re.compile(r"^https://\S+$"),
    "pointer": re.compile(r"^(?:/(?:[^~/]|~[01])*)*$"),
}
DOC_PATH_RE = r"^docs/research/[A-Za-z0-9][A-Za-z0-9._-]*\.(md|tsv|json)$"
SHA_RE = r"^[a-f0-9]{64}$"
ID_RE = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"

TSV_KEYS = {STYLES_TSV_NAME: "item", "style-wave.tsv": "profile"}
TSV_SHAPES = {
    STYLES_TSV_NAME: (27, 183),
    "style-literature.tsv": (14, 24),
    "style-wave.tsv": (14, 24),
    "evidence-sources.tsv": (5, 239),
    MODE2_TSV_NAME: (7, 577),
}
STYLES_CELL_COUNTS = {"E": 99, "V": 11, "H": 57, "?": 4225}
STYLES_COLS = ["item", "label", "G", *(str(i) for i in range(1, 25))]


class DocType(StrEnum):
    """Тип документа в реестре docs/research/manifest.json."""

    EMPIRICAL_STUDY = "empirical_study"
    CATALOG_TSV = "catalog_tsv"
    MIGRATION_INDEX = "migration_index"
    EXTERNAL_NORM = "external_norm"
    EXTERNAL_PAPER = "external_paper"


class EvidenceClass(StrEnum):
    """Класс доказательности документа или секции Markdown."""

    PROVEN_FACT = "proven_fact"
    ENGINEERING_DECISION = "engineering_decision"
    HYPOTHESIS = "hypothesis"


@dataclass(frozen=True)
class SectionSpan:
    """Проверенный диапазон тела секции Markdown (для шага 0.2)."""

    anchor: str
    level: int
    heading: str
    body_start: int
    body_end: int
    sha256: str


@dataclass(frozen=True)
class CheckSummary:
    """Счётчики успешной сверки реестра."""

    docs: int
    anchors: int
    tsv_rows: int
    scenarios: int


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HeadingSection(_Strict):
    heading: str = Field(min_length=1)
    level: int = Field(ge=1, le=6)
    anchor: str = Field(pattern=r"^#src-[a-zа-яё0-9]+(?:-[a-zа-яё0-9]+)*$")
    sha256: str = Field(pattern=SHA_RE)
    evidence_class: EvidenceClass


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

    @field_validator("effective")
    @classmethod
    def _check_calendar_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value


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

    @model_validator(mode="after")
    def _check_shape(self) -> DocumentRecord:
        suffix = Path(self.path).suffix
        _check_extension_shape(self, suffix)
        _check_external_shape(self)
        return self


def _check_extension_shape(doc: DocumentRecord, suffix: str) -> None:
    if suffix == ".md":
        ok_type = doc.doc_type in {
            DocType.EMPIRICAL_STUDY, DocType.EXTERNAL_NORM, DocType.EXTERNAL_PAPER,
        }
        if not ok_type or not isinstance(doc.sections, list):
            raise ValueError(f"{doc.path}: несовместимые doc_type/sections для .md")
    elif suffix == ".tsv":
        if doc.doc_type is not DocType.CATALOG_TSV or not isinstance(doc.sections, TableSections):
            raise ValueError(f"{doc.path}: несовместимые doc_type/sections для .tsv")
    else:
        ok_type = doc.doc_type in {DocType.EMPIRICAL_STUDY, DocType.MIGRATION_INDEX}
        if not ok_type or not isinstance(doc.sections, JsonSections):
            raise ValueError(f"{doc.path}: несовместимые doc_type/sections для .json")


def _check_external_shape(doc: DocumentRecord) -> None:
    if doc.doc_type is DocType.EXTERNAL_NORM:
        if not isinstance(doc.external, NormExternal):
            raise ValueError(f"{doc.path}: требуется блок external (norm)")
    elif doc.doc_type is DocType.EXTERNAL_PAPER:
        if not isinstance(doc.external, PaperExternal):
            raise ValueError(f"{doc.path}: требуется блок external (paper)")
    elif doc.external is not None:
        raise ValueError(f"{doc.path}: лишний блок external")


class ResearchManifest(_Strict):
    schema_version: int
    baseline: str
    archive: str
    documents: list[DocumentRecord] = Field(min_length=1)


class ScenarioIndexPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    revision: str
    scope: Any
    scenarios: list[dict[str, Any]]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _flip_fence(state: str | None, marker: str) -> str | None:
    ch = marker[0]
    return ch if state is None else (None if state == ch else state)


def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"повторный ключ JSON: {key}")
        out[key] = value
    return out


def _no_const(token: str) -> Any:
    raise ValueError(f"недопустимая константа JSON: {token}")


def load_json_strict(path: Path) -> Any:
    """Читает JSON без дубликатов ключей и без NaN/Infinity."""
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_no_dup_pairs,
        parse_constant=_no_const,
    )


def _require_anchor(lines: list[bytes], idx: int, name: str) -> tuple[str, int]:
    if idx < 2 or lines[idx - 1].rstrip(b"\r\n"):
        raise ValueError(f"{name}:{idx + 1}: заголовок без <a id='src-...'>")
    raw_anchor = lines[idx - 2].rstrip(b"\r\n").decode("utf-8")
    hit = RE_PATTERNS["anchor"].match(raw_anchor)
    if hit is None:
        raise ValueError(f"{name}:{idx - 1}: некорректный якорь")
    return f"#{hit.group(1)}", len(lines[idx - 1]) + len(lines[idx - 2])


@dataclass
class _MdScan:
    name: str
    lines: list[bytes]
    seen: set[str]
    headers: list[tuple[str, int, str, int, int]]


def parse_markdown_spans(path: Path) -> list[SectionSpan]:
    """Разбирает Markdown в байтах и возвращает проверенные диапазоны секций."""
    raw = path.read_bytes()
    state = _MdScan(path.name, raw.splitlines(keepends=True), set(), [])
    fence: str | None = None
    pos = 0
    for idx, line in enumerate(state.lines):
        start = pos
        pos += len(line)
        text = line.rstrip(b"\r\n").decode("utf-8")
        if fm := RE_PATTERNS["fence"].match(text):
            fence = _flip_fence(fence, fm.group(1))
        elif fence is None:
            _collect_md_line(text, idx, start, state)
    orphans = state.seen - {h[0] for h in state.headers}
    if orphans:
        raise ValueError(f"{path.name}: якоря без заголовков {sorted(orphans)}")
    return _build_spans(raw, state.headers)


def _collect_md_line(text: str, idx: int, start: int, state: _MdScan) -> None:
    if am := RE_PATTERNS["anchor"].match(text):
        aid = f"#{am.group(1)}"
        if aid in state.seen:
            raise ValueError(f"{state.name}:{idx + 1}: дубликат якоря {aid}")
        state.seen.add(aid)
    if hm := RE_PATTERNS["atx"].match(text):
        aid, pre_len = _require_anchor(state.lines, idx, state.name)
        state.headers.append((aid, len(hm.group(1)), hm.group(2), start - pre_len, start))


def _build_spans(raw: bytes, headers: list[tuple[str, int, str, int, int]]) -> list[SectionSpan]:
    spans: list[SectionSpan] = []
    for idx, (anchor, level, heading, _anc_off, body_start) in enumerate(headers):
        body_end = headers[idx + 1][3] if idx + 1 < len(headers) else len(raw)
        spans.append(SectionSpan(
            anchor=anchor, level=level, heading=heading,
            body_start=body_start, body_end=body_end,
            sha256=_sha256(raw[body_start:body_end]),
        ))
    return spans


def scan_markdown(
    path: Path,
    classes: Mapping[str, EvidenceClass] | None = None,
    default_class: EvidenceClass = EvidenceClass.PROVEN_FACT,
) -> list[dict[str, Any]]:
    """Собирает записи HeadingSection с сохранением evidence_class по якорю."""
    mapping = classes or {}
    return [
        {
            "anchor": span.anchor,
            "level": span.level,
            "heading": span.heading,
            "sha256": span.sha256,
            "evidence_class": mapping.get(span.anchor, default_class).value,
        }
        for span in parse_markdown_spans(path)
    ]


def scan_tsv(path: Path, key_col: str) -> dict[str, Any]:
    """Разбирает TSV и проверяет ширину строк и уникальность ключей."""
    header, rows = read_tsv_rows(path)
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
    """Разрешает JSON Pointer (RFC 6901), включая строгие индексы массива."""
    if not pointer or not RE_PATTERNS["pointer"].match(pointer):
        raise ValueError(f"некорректный JSON Pointer: {pointer!r}")
    node = doc
    for raw_part in pointer.split("/")[1:]:
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and _is_valid_index(part, len(node)):
            node = node[int(part)]
        else:
            raise ValueError(f"JSON Pointer не найден: {pointer}")
    return node


def _is_valid_index(part: str, size: int) -> bool:
    if part == "0":
        return size > 0
    return part.isdigit() and not part.startswith("0") and int(part) < size


def scan_json_pointers(path: Path) -> tuple[dict[str, Any], int]:
    """Собирает канонический список указателей и число сценариев (для индекса)."""
    data = load_json_strict(path)
    pointers = [f"/{_escape_ptr(k)}" for k in sorted(data)]
    scenario_count = 0
    if path.name == SCENARIO_INDEX_NAME:
        index_obj = ScenarioIndexPayload.model_validate(data)
        scenario_count = len(index_obj.scenarios)
        pointers.extend(f"/scenarios/{idx}" for idx in range(scenario_count))
    return {"pointers": pointers}, scenario_count


def _plain_md_lines(path: Path) -> list[str]:
    fence: str | None = None
    lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if fm := RE_PATTERNS["fence"].match(line):
            fence = _flip_fence(fence, fm.group(1))
        elif fence is None:
            lines.append(RE_PATTERNS["code"].sub("", line))
    return lines


def _check_links(root: Path, path: Path, by_rel: dict[str, DocumentRecord]) -> None:
    research_root = (root / RESEARCH_REL).resolve()
    root_resolved = root.resolve()
    for line in _plain_md_lines(path):
        for target in RE_PATTERNS["link"].findall(line):
            if target.startswith(("https://", "http://")):
                continue
            _verify_one_link(target, path, (root_resolved, research_root), by_rel)


def _verify_one_link(
    target: str,
    source: Path,
    roots: tuple[Path, Path],
    by_rel: dict[str, DocumentRecord],
) -> None:
    root_resolved, research_root = roots
    name, _, frag = target.partition("#")
    dest = (source if not name else source.parent / name).resolve()
    if dest.parent != research_root or not dest.is_file():
        raise ValueError(f"{source.name}: битая или выходящая ссылка {target}")
    rel = dest.relative_to(root_resolved).as_posix()
    if rel not in by_rel:
        raise ValueError(f"{source.name}: цель ссылки не в реестре: {target}")
    if frag:
        _check_fragment(dest, frag, by_rel[rel], source.name)


def _check_fragment(dest: Path, frag: str, record: DocumentRecord, src: str) -> None:
    if isinstance(record.sections, list):
        if f"#{frag}" not in {sec.anchor for sec in record.sections}:
            raise ValueError(f"{src}: нет якоря #{frag} в {dest.name}")
    elif isinstance(record.sections, TableSections):
        if frag not in record.sections.row_ids:
            raise ValueError(f"{src}: нет строки #{frag} в {dest.name}")
    else:
        resolve_pointer(load_json_strict(dest), frag)


def _check_tsv_semantics(path: Path) -> int:
    header, rows = read_tsv_rows(path)
    exp_cols, exp_rows = TSV_SHAPES[path.name]
    if len(header) != exp_cols or len(rows) != exp_rows:
        raise ValueError(f"{path.name}: форма {len(rows)}x{len(header)} != {exp_rows}x{exp_cols}")
    if path.name == MODE2_TSV_NAME:
        return verify_tsv_file(path)
    if path.name == STYLES_TSV_NAME:
        _check_styles_matrix(path.name, header, rows)
    return len(rows)


def _check_styles_matrix(name: str, header: list[str], rows: list[list[str]]) -> None:
    if header != STYLES_COLS or [r[0] for r in rows] != [str(i) for i in range(1, 184)]:
        raise ValueError(f"{name}: нарушена шапка или порядок item")
    counts = Counter(cell for row in rows for cell in row[3:])
    if dict(counts) != STYLES_CELL_COUNTS:
        raise ValueError(f"{name}: счётчики ячеек {dict(counts)} != {STYLES_CELL_COUNTS}")
    without_ev = sum(1 for row in rows if not {"E", "V"}.intersection(row[3:]))
    if without_ev != 120:
        raise ValueError(f"{name}: строк без E/V {without_ev} != 120")


def _check_external_pinned(doc: DocumentRecord, name: str) -> None:
    if name in EXTERNAL_PINNED:
        exp_type, exp_ver = EXTERNAL_PINNED[name]
        if doc.doc_type.value != exp_type or doc.version != exp_ver:
            raise ValueError(f"{doc.path}: реквизиты external не совпали с эталоном")
    elif doc.external is not None or doc.doc_type in {
        DocType.EXTERNAL_NORM, DocType.EXTERNAL_PAPER,
    }:
        raise ValueError(f"{doc.path}: роль external разрешена только для EXTERNAL_PINNED")


def check_origin_rules(doc: DocumentRecord) -> None:
    """Проверяет роль, происхождение и принадлежность EXTERNAL_PINNED документа реестра."""
    _check_origin_rules(doc)


def _check_origin_rules(doc: DocumentRecord) -> None:
    name = Path(doc.path).name
    is_index = name == SCENARIO_INDEX_NAME
    if is_index != (doc.doc_type is DocType.MIGRATION_INDEX):
        raise ValueError(f"{doc.path}: неверный doc_type для роли migration_index")
    _check_external_pinned(doc, name)
    if doc.external is not None:
        _check_external_origin(doc)
    elif name in ARCHIVE_MD_PINNED:
        exp = (*ARCHIVE_MD_PINNED[name], ARCHIVE_SHA, ARCHIVE_SHA[:8])
        got = (doc.source_path, doc.origin_sha256, doc.sha256, doc.origin_commit, doc.version)
        if got != exp:
            raise ValueError(f"{doc.path}: нарушена фиксация архивного Markdown")
    elif name == MODE2_TSV_NAME:
        if (doc.origin_sha256, doc.origin_commit, doc.version) != (
            MODE2_ORIGIN_SHA, BASELINE_SHA, "1.0"
        ):
            raise ValueError(f"{doc.path}: неверное происхождение таблицы Режима 2")
    elif name not in AUTHOR_NAMES:
        _check_byte_import_origin(doc)


def _check_external_origin(doc: DocumentRecord) -> None:
    if doc.external is None or any(not RE_PATTERNS["url"].match(u) for u in doc.external.urls):
        raise ValueError(f"{doc.path}: некорректный URL в external")
    if doc.origin_commit is not None or doc.origin_sha256 is not None:
        raise ValueError(f"{doc.path}: внешний источник не должен иметь origin_commit/sha")


def _check_byte_import_origin(doc: DocumentRecord) -> None:
    if doc.origin_sha256 is None or doc.sha256 != doc.origin_sha256:
        raise ValueError(f"{doc.path}: sha256 != origin_sha256 для побайтного импорта")
    name = Path(doc.path).name
    if name == SCENARIO_INDEX_NAME:
        exp_commit, exp_ver = BASELINE_SHA, BASELINE_SHA
    elif name in ARCHIVE_BYTE_IMPORTS:
        exp_commit, exp_ver = ARCHIVE_SHA, ARCHIVE_SHA[:8]
    else:
        exp_commit, exp_ver = None, PILOT_VERSIONS.get(name.split("-", 1)[0])
    if (doc.origin_commit, doc.version) != (exp_commit, exp_ver):
        raise ValueError(f"{doc.path}: неверные origin_commit/version для импорта")


def _check_research_dir_safe(root: Path) -> Path:
    docs_dir = root / "docs"
    research_dir = root / RESEARCH_REL
    manifest_path = research_dir / MANIFEST_NAME
    if docs_dir.is_symlink() or research_dir.is_symlink() or manifest_path.is_symlink():
        raise ValueError("запрещён симлинк на docs/, docs/research/ или manifest.json")
    return manifest_path


def _safe_doc_path(root: Path, rel: str) -> Path:
    research_root = (root / RESEARCH_REL).resolve()
    candidate = root / rel
    if candidate.is_symlink() or candidate.resolve().parent != research_root:
        raise ValueError(f"небезопасный путь документа: {rel}")
    return candidate


def _check_disk_inventory(root: Path, records: list[DocumentRecord]) -> None:
    research_dir = root / RESEARCH_REL
    disk_rels: set[str] = set()
    for item in research_dir.rglob("*"):
        rel = item.relative_to(root).as_posix()
        _safe_doc_path(root, rel)
        if item.is_file():
            disk_rels.add(rel)
    listed = {doc.path for doc in records}
    expected = listed | {MANIFEST_REL}
    if disk_rels != expected or len(records) != EXPECTED_DOC_COUNT:
        raise ValueError(f"расхождение состава docs/research: {sorted(disk_rels ^ expected)}")


def _check_ids_and_refs(records: list[DocumentRecord]) -> dict[str, DocumentRecord]:
    ids = [doc.id for doc in records]
    paths = [doc.path.lower() for doc in records]
    if ids != sorted(ids) or len(ids) != len(set(ids)) or len(paths) != len(set(paths)):
        raise ValueError("идентификаторы не отсортированы или содержат дубль id/пути")
    known = set(ids)
    for doc in records:
        if doc.id in doc.related_ids or any(rid not in known for rid in doc.related_ids):
            raise ValueError(f"{doc.id}: некорректный related_ids")
    return {doc.path: doc for doc in records}


def _check_one_doc(
    root: Path,
    doc: DocumentRecord,
    by_rel: dict[str, DocumentRecord],
) -> tuple[int, int, int]:
    path = _safe_doc_path(root, doc.path)
    raw = path.read_bytes()
    if len(raw) != doc.size_bytes or _sha256(raw) != doc.sha256:
        raise ValueError(f"{doc.path}: размер или SHA-256 не совпал")
    counts = (0, 0, 0)
    if path.suffix == ".md" and isinstance(doc.sections, list):
        counts = _check_md_doc(root, doc, doc.sections, by_rel)
    elif path.suffix == ".tsv" and isinstance(doc.sections, TableSections):
        tsv_rows = _check_tsv_semantics(path)
        if doc.sections.model_dump() != scan_tsv(path, TSV_KEYS.get(path.name, "id")):
            raise ValueError(f"{doc.path}: структура TSV не совпала")
        counts = (0, tsv_rows, 0)
    elif isinstance(doc.sections, JsonSections):
        counts = (0, 0, _check_json_doc(path, doc, doc.sections))
    _check_origin_rules(doc)
    return counts


def _check_md_doc(
    root: Path,
    doc: DocumentRecord,
    sections: list[HeadingSection],
    by_rel: dict[str, DocumentRecord],
) -> tuple[int, int, int]:
    path = root / doc.path
    classes = {sec.anchor: sec.evidence_class for sec in sections}
    rebuilt = scan_markdown(path, classes=classes, default_class=doc.evidence_class)
    if [s.model_dump(mode="json") for s in sections] != rebuilt:
        raise ValueError(f"{doc.path}: секции или якоря не совпали")
    _check_links(root, path, by_rel)
    return len(sections), 0, 0


def _check_json_doc(path: Path, doc: DocumentRecord, sections: JsonSections) -> int:
    if path.name == SCENARIO_INDEX_NAME and doc.sha256 != SCENARIO_INDEX_SHA:
        raise ValueError(f"{doc.path}: SHA-256 индекса сценариев не совпал")
    expected, scenarios = scan_json_pointers(path)
    if sections.pointers != expected["pointers"]:
        raise ValueError(f"{doc.path}: список JSON Pointer не совпал с пересчётом")
    return scenarios


def validate_manifest(root: Path, manifest: ResearchManifest) -> CheckSummary:
    """Проверяет весь реестр и возвращает сводку счётчиков."""
    if manifest.schema_version != 1 or manifest.baseline != BASELINE_SHA:
        raise ValueError("неверные schema_version или baseline")
    if manifest.archive != ARCHIVE_SHA:
        raise ValueError("неверный archive")
    by_rel = _check_ids_and_refs(manifest.documents)
    _check_disk_inventory(root, manifest.documents)
    anchors = tsv_rows = scenarios = 0
    for doc in manifest.documents:
        a_cnt, t_cnt, s_cnt = _check_one_doc(root, doc, by_rel)
        anchors += a_cnt
        tsv_rows += t_cnt
        scenarios += s_cnt
    return CheckSummary(len(manifest.documents), anchors, tsv_rows, scenarios)


def _serialize(manifest: ResearchManifest) -> bytes:
    payload = manifest.model_dump(mode="json")
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    return (text + "\n").encode("utf-8")


def _rebuild_doc(root: Path, doc: DocumentRecord) -> DocumentRecord:
    path = _safe_doc_path(root, doc.path)
    data = path.read_bytes()
    updates: dict[str, Any] = {"size_bytes": len(data), "sha256": _sha256(data)}
    if path.suffix == ".md" and isinstance(doc.sections, list):
        old_classes = {s.anchor: s.evidence_class for s in doc.sections}
        rebuilt_md = scan_markdown(path, classes=old_classes, default_class=doc.evidence_class)
        dropped = set(old_classes) - {sec["anchor"] for sec in rebuilt_md}
        if dropped:
            raise ValueError(f"{doc.path}: пропали объявленные якоря {sorted(dropped)}")
        updates["sections"] = [HeadingSection.model_validate(sec) for sec in rebuilt_md]
    elif path.suffix == ".tsv":
        updates["sections"] = TableSections.model_validate(
            scan_tsv(path, TSV_KEYS.get(path.name, "id"))
        )
    else:
        ptrs, _ = scan_json_pointers(path)
        updates["sections"] = JsonSections.model_validate(ptrs)
    return doc.model_copy(update=updates)


def build_manifest(root: Path) -> ResearchManifest:
    """Пересчитывает size_bytes, sha256 и sections из типизированных деклараций."""
    manifest_path = _check_research_dir_safe(root)
    declared = ResearchManifest.model_validate(load_json_strict(manifest_path))
    docs = [_rebuild_doc(root, doc) for doc in declared.documents]
    return declared.model_copy(update={"documents": sorted(docs, key=lambda d: d.id)})


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Манифест первоисточников LUME-2 (gf#865)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--build", action="store_true")
    parser.add_argument("--root", type=Path, default=_REPO)
    return parser


def _format_summary(summary: CheckSummary) -> str:
    return (
        f"sha256 {summary.docs}/{summary.docs} (100%) | "
        f"missing=0 extra=0 bad_anchors=0 | "
        f"anchors={summary.anchors} tsv_rows={summary.tsv_rows} scenarios={summary.scenarios}"
    )


def main(argv: list[str] | None = None) -> int:
    """Точка входа CLI: 0 — успех, 1 — ошибка данных, 2 — неверные аргументы."""
    args, code = parse_cli(_build_parser(), argv)
    if args is None:
        return code
    try:
        manifest_path = _check_research_dir_safe(args.root)
        if args.build:
            built = build_manifest(args.root)
            summary = validate_manifest(args.root, built)
            write_bytes_atomic(manifest_path, _serialize(built))
        else:
            raw_bytes = manifest_path.read_bytes()
            loaded = ResearchManifest.model_validate(load_json_strict(manifest_path))
            if raw_bytes != _serialize(loaded):
                raise ValueError("manifest.json не в канонической сериализации")
            summary = validate_manifest(args.root, loaded)
    except (OSError, ValueError, KeyError, TypeError, ValidationError) as exc:
        print(f"gf865 manifest: {exc}", file=sys.stderr)
        return 1
    print(_format_summary(summary))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

"""Контрактные тесты манифеста первоисточников LUME-2 и расчёта Режима 2 (gf#865).

Контракт инструментов (подключаются лениво, без ошибок сбора на базовой ветке):

- ``tools.research_manifest.main(argv: list[str] | None = None) -> int``:
  взаимоисключающие ``--check`` и ``--build``, опциональный ``--root PATH``;
  ``--check`` не пишет на диск, при успехе печатает строку с ``sha256 53/53 (100%)``
  и счётчиками инвентаря/якорей/TSV/сценариев и возвращает ``0``;
  ошибка данных — ``1``, неверные аргументы — ``2``.
- ``tools.research_manifest.parse_markdown_spans(path: Path)``:
  возвращает последовательность ``SectionSpan`` с интервалами тела для шага 0.2.
- ``tools.research_mode2.main(argv: list[str] | None = None) -> int``:
  ``--check``, ``--from-markup --check`` и ``--from-markup --write``, опциональный ``--root PATH``;
  запись атомарна строго после проверки счётчиков; успех — ``0``, ошибка — ``1``, аргументы — ``2``.
- ``tools.research_mode2.measure_openings(rows, epsilon_m) -> dict[str, dict[str, int]]``:
  принимает строки с полями ``kind``, ``x_m``, ``width_m`` и ``Decimal`` допуск ``epsilon_m``.
"""

from __future__ import annotations

import csv
import hashlib
import importlib
import json
import re
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from genfacade.schema import OpeningKind

ROOT = Path(__file__).resolve().parents[2]
RESEARCH = Path("docs/research")
MANIFEST_REL = RESEARCH / "manifest.json"
DOCS_README = Path("docs/README.md")
BASELINE = "4c930ba636c64595d09418e3643daa7db1e3c654"
ARCHIVE = "017035208482ac937755172219b8610e345d2a58"
MANUAL_MANIFEST_SHA = "9d3a1ec40663b53ad2d3f65fffdd02589caf33b2cfcd884cb747e603beeb835f"
MODE2_TSV_SHA = "15166999db746a4831bd23cc0f396c1757645cc81750138eaf1cf3fe86c65e83"
MODE2_TSV_SIZE = 40398
INDEX_SHA = "762962d6c3eb4a78863194bdf196d7045669ed84792535df3ffd96e001338f94"
MD_ANCHOR_PAT = re.compile(r'^<a id="(src-[a-zа-яё0-9]+(?:-[a-zа-яё0-9]+)*)"></a>$')
MD_ATX_PAT = re.compile(r"^(#{1,6}) (.+)$")
MD_FENCE_PAT = re.compile(r"^(`{3,}|~{3,})")
MD_LINK_PAT = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
MD_CODE_PAT = re.compile(r"`[^`\n]*`")

DOC_TYPES = frozenset({
    "empirical_study",
    "catalog_tsv",
    "migration_index",
    "external_norm",
    "external_paper",
})
EVIDENCE_CLASSES = frozenset({"proven_fact", "engineering_decision", "hypothesis"})
PILOT_REF = "pilot:gf5-pilot@2026-12-24"
INDEX_REF = "bb:thr_mufgw7nrv5@4c930ba6"
ARCHIVE_REF = "origin/research/lume-prehistory-archive@01703520"
MAIN_REF = "origin/main@4c930ba6"

# 18 отчётов и таблиц из docs/hybrid/ архива A: имя -> (исходный путь, SHA-256 входа).
ARCHIVE_IMPORTS: dict[str, tuple[str, str]] = {
    "styles.md": (
        "docs/hybrid/gf21/styles.md",
        "1795252956bc8a88573b6f007efbcad3d5e60600c7d4427013e9e26e5ee7ca8c",
    ),
    "styles-24x183.tsv": (
        "docs/hybrid/gf21/styles.tsv",
        "aef49225f978f1517b49033bbdad46dd98347fc50db879c0f868110ab9ee3d33",
    ),
    "style-literature.md": (
        "docs/hybrid/gf21/style-literature.md",
        "218eaab3221e0725a608a8f9b62d73e5d1d39b3b7ea096c78cde7c0bc18d3cc6",
    ),
    "style-literature.tsv": (
        "docs/hybrid/gf21/style-literature.tsv",
        "a25a4896ed1598e836ea9888d8e472aaee60f7ab164cdf41600c07767c443524",
    ),
    "evidence-sources.tsv": (
        "docs/hybrid/gf21/evidence-sources.tsv",
        "5d75767b236e533948727da3b317ba67f9ddfa8920a48776c79d012b017befd5",
    ),
    "style-wave.md": (
        "docs/hybrid/gf32/style-wave.md",
        "03605bf42f83715b59b81cd833b737601a88e866c4a6adb4dad1e8e859440817",
    ),
    "style-wave.tsv": (
        "docs/hybrid/gf32/style-wave.tsv",
        "6c86c28b565a9e651ecbc6400a1c02fa5d67a9a5ec43f79f95ebd64abdea8438",
    ),
    "studio-37-final.md": (
        "docs/hybrid/gf37/final.md",
        "b01adf43ce6bd462794718c3b996ee06473b1b6611dbca3b688bffbda8050a18",
    ),
    "studio-37-protocol.md": (
        "docs/hybrid/gf37/final-protocol.md",
        "98f0a31146f3174e90543ee6b33240718fcb3bbc154dbb73ee3aa9fcc43236f7",
    ),
    "studio-37-results.json": (
        "docs/hybrid/gf37/final-results.json",
        "530e85bdc3c223d9dbdd9ccf68985e5d33545de8bad0081b617eee09936aaafe",
    ),
    "studio-37-strict.json": (
        "docs/hybrid/gf37/final-strict.json",
        "9d936b88c31e9833c96c6a8c70d6e3311d157415324c9d73a4fab6b2c04f437f",
    ),
    "physics.md": (
        "docs/hybrid/gf862/physics.md",
        "cec5cdf5e396fde53f4a8c176cac98a0d794f1a8a84b16dd758bd44bea85a454",
    ),
    "gf862-protocol.md": (
        "docs/hybrid/gf862/protocol.md",
        "a2d2969dcf619fd100c039c24264dd106c1c1704bd3c7c45aad6e04ad5a2a448",
    ),
    "gf862-grid.md": (
        "docs/hybrid/gf862/grid.md",
        "31d715199bb54c77cde8a8969b453fd8d7d6bf2274c83ba84f2632805c6ed87d",
    ),
    "gf862-results.md": (
        "docs/hybrid/gf862/results.md",
        "61c762ca22137e278921d8c5419bef3ceaee6661ec08a141c9d8b72bc567a4bf",
    ),
    "gf863-protocol.md": (
        "docs/hybrid/gf863/protocol.md",
        "02ee0c8ff0181b76c6cd16f4bda1823d736266cbb2485dd3721617c78f234bd8",
    ),
    "gf863-metric-corrected-protocol.md": (
        "docs/hybrid/gf863/metric-corrected-protocol.md",
        "2ac185f96f18bd1d7611e8ecfeb1afc7e7f02d98ced796a763ddfd57fcd466fa",
    ),
    "gf863-results.md": (
        "docs/hybrid/gf863/results.md",
        "2eab752c7e176f6baffea0011a99afcdbb887b398a5bec10e65d1bfe0d02eabd",
    ),
}

# 22 выгрузки стенда из outputs/ пилота: имя -> (исходный путь, SHA-256).
PILOT_OUTPUTS: dict[str, tuple[str, str]] = {
    "gf862-physics-inputs.json": (
        "outputs/gf862/physics/manifest.json",
        "8a391f3101af1d46f40bf1dcbfd5f9f5332fad1a9f579d1c8c4ba5bc7c2667d5",
    ),
    "gf862-physics-summary.json": (
        "outputs/gf862/physics/summary.json",
        "7ba3c2b52f07182e8d2ac6bec19d48447c128c682499e573bfd6302a818dd78d",
    ),
    "gf862-physics-compare.json": (
        "outputs/gf862/physics/compare.json",
        "1a5828c9f61882528b46828b4f5376ea72e83ceab3b07b6989721aba49db6a1c",
    ),
    "gf862-grid-summary.json": (
        "outputs/gf862/grid/summary.json",
        "6b936d34147d375896f3df5ca979159569306a09c488a016b334ec1561d9172a",
    ),
    "gf862-grid-breakdown.json": (
        "outputs/gf862/grid/breakdown.json",
        "7665e0115c68c587dc35073c81517c4ec046c8359aaa47dac82459633ed5543d",
    ),
    "gf862-summary.json": (
        "outputs/gf862/summary.json",
        "7784fffb20f1012f5336c3841c52469210481712858988d6c863fe473a28e4a0",
    ),
    "gf862-extra-summary.json": (
        "outputs/gf862/extra/summary.json",
        "65d8f30a821aeb11ec6c03fc9e8dc653a6b2bbe6e70415b1663e510840f25583",
    ),
    "gf862-critic-summary.json": (
        "outputs/gf862/critic/summary.json",
        "ad0e46a3cbaa7efcc33f16d801c29af4f9fa566fe8bef1553b8492c27e225768",
    ),
    "gf862-critic-split.json": (
        "outputs/gf862/critic/split_manifest.json",
        "240360d91026661b3a56c2d70fc3b2526d17e7ce4ab59d9d68ab5d2139f08759",
    ),
    "gf862-parser-summary.json": (
        "outputs/gf862/parser/summary.json",
        "be9a9add533322b1f9f62903da19937ec0038592d731e6f55dbbed84982829c7",
    ),
    "gf862-parser-replay.json": (
        "outputs/gf862/parser/replay/summary.json",
        "e22b4fcfdd1624717a7377a6d5732908432a4033812c387162857e1320450f10",
    ),
    "gf862-overrides-summary.json": (
        "outputs/gf862/overrides/summary.json",
        "24e3922db595cce6d434b2ad65a035e3e9349d22665e9291be1265eb33bdacb0",
    ),
    "gf863-metric-summary.json": (
        "outputs/gf863/metric/summary.json",
        "6e76cc5aa3a618e0a211eee362420c8735eba319ae8990e9d0c118a9bae0e01f",
    ),
    "gf863-metric-corrected.json": (
        "outputs/gf863/metric/corrected_summary.json",
        "3ecec365b8712a6af43de7252d030cda9982086767d3e422a85221146aff552b",
    ),
    "gf863-cegar-summary.json": (
        "outputs/gf863/cegar/summary.json",
        "e31558d6ec6d1f5e942e0c3187acb4e64a6c392901564b63df719f59b3fdb201",
    ),
    "gf863-zero-summary.json": (
        "outputs/gf863/zero/summary.json",
        "c0d89a5a09285893009850dbac1002e6ae9a13124c84c781653bfea68af40e7a",
    ),
    "gf863-distances-summary.json": (
        "outputs/gf863/distances/summary.json",
        "10af4f4bebc075138aa3637f24eb51420608cd6518c72a59d7ddb9b79190b61d",
    ),
    "gf863-dpp-inputs.json": (
        "outputs/gf863/dpp/manifest.json",
        "4dacadbae913080c310f773238429e5ff610283a661938382762b8b122273969",
    ),
    "gf863-dpp-summary.json": (
        "outputs/gf863/dpp/summary.json",
        "6e126b64b76bd0bc9003485f6486f158b2fad4f43df3cc48ac2aef1d4ca54033",
    ),
    "gf863-style-summary.json": (
        "outputs/gf863/style/summary.json",
        "d9da630cc9a7eff696d3a86c0cfcb53e85f4fa76eed2685906787280c028637c",
    ),
    "gf863-sensitivity.json": (
        "outputs/gf863/sensitivity.json",
        "71aed637badaa32be56a8f652c49b61247585807c1aa01604c67e20eb4281c16",
    ),
    "gf863-stress.json": (
        "outputs/gf863/stress.json",
        "8143dc6d2125ed29245e71b9d1fb09ef6121a5a7029f47950274b95d8978c2b4",
    ),
}

NORM_REQUISITES: dict[str, dict[str, str]] = {
    "sp-7-13130-2013": {
        "designation": "СП 7.13130.2013",
        "order": "251",
        "effective": "2025-07-01",
        "locator": "5.10",
    },
    "gost-r-21-101-2026": {
        "designation": "ГОСТ Р 21.101-2026",
        "order": "129-ст",
        "effective": "2026-04-01",
        "locator": "5.4.3",
    },
    "gost-21-501-2018": {
        "designation": "ГОСТ 21.501-2018",
        "order": "1121-ст",
        "effective": "2019-06-01",
        "locator": "5.4.2",
    },
}

PAPER_REQUISITES: dict[str, tuple[str, str | None]] = {
    "twister": ("10.48550/arXiv.2609.35609", "2609.35609v1"),
    "layoutdm": ("10.48550/arXiv.2303.08137", "2303.08137v1"),
    "3dbag": ("10.14358/PERS.21-00032R2", None),
    "buildingnet": ("10.48550/arXiv.2110.04955", "2110.04955v1"),
    "resplan": ("10.48550/arXiv.2508.14006", "2508.14006v2"),
}

AUTHOR_DOCS: dict[str, str] = {
    "README.md": "gf#865",
    "mode2-method.md": "gf#865",
    "dp-smc-formalism.md": "gf#879",
}
NEW_DOCS = (
    frozenset(AUTHOR_DOCS)
    | frozenset({"mode2-openings.tsv"})
    | frozenset(f"{name}.md" for name in NORM_REQUISITES)
    | frozenset(f"{name}.md" for name in PAPER_REQUISITES)
)
EXPECTED_FILES = (
    frozenset(ARCHIVE_IMPORTS)
    | frozenset(PILOT_OUTPUTS)
    | frozenset({"lume-v2-scenario-index.json"})
    | NEW_DOCS
)
SPEC_COUNTS = {
    "data": 73,
    "evaluation": 63,
    "facade": 153,
    "generation": 83,
    "integration": 5,
    "plan-input": 20,
    "task": 9,
}
MODE2_EXPECTED = {
    OpeningKind.WINDOW.value: (462, 440, 455, 444, 458),
    # У всех 50 дверей min d(x_m) = 0.0000931 м > 1e-6 м (исправление опечатки 49/572 из плана §5).
    OpeningKind.DOOR.value: (50, 45, 49, 48, 50),
    OpeningKind.ENTRANCE.value: (65, 61, 62, 62, 65),
    "all": (577, 546, 566, 554, 573),
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _load_tool(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name == name:
            pytest.fail(f"gf865: research tool contract missing: {name}")
        raise


def _require_file(rel: Path, root: Path = ROOT) -> Path:
    path = root / rel
    assert path.is_file(), f"gf865: missing {rel.as_posix()}"
    return path


def _load_manifest(root: Path = ROOT) -> dict[str, Any]:
    path = _require_file(MANIFEST_REL, root)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["baseline"] == BASELINE
    assert data["archive"] == ARCHIVE
    return data


def _docs_by_name(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {Path(doc["path"]).name: doc for doc in manifest["documents"]}


def _write_manifest(root: Path, manifest: dict[str, Any]) -> None:
    text = json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    (root / MANIFEST_REL).write_text(text + "\n", encoding="utf-8")


def _read_tsv(path: Path) -> tuple[list[str], list[list[str]]]:
    rows = list(csv.reader(path.read_text(encoding="utf-8").splitlines(),
                           delimiter="\t", quoting=csv.QUOTE_NONE))
    return rows[0], rows[1:]


def _step_fence(current: str | None, marker: str) -> str | None:
    char = marker[0]
    return char if current is None else (None if current == char else current)


def _scan_markdown(path: Path) -> list[dict[str, Any]]:
    """Независимый разбор явных якорей <a id="src-..."></a> и ATX-заголовков вне fenced code."""
    raw = path.read_bytes()
    lines = raw.decode("utf-8").splitlines(keepends=True)
    byte_pos = 0
    fence: str | None = None
    found: list[dict[str, Any]] = []
    for idx, raw_line in enumerate(lines):
        line_start = byte_pos
        byte_pos += len(raw_line.encode("utf-8"))
        text = raw_line.rstrip("\r\n")
        if fm := MD_FENCE_PAT.match(text):
            fence = _step_fence(fence, fm.group(1))
            continue
        if fence is None and (hm := MD_ATX_PAT.match(text)):
            anchor, anchor_off = _extract_anchor(lines, idx, line_start)
            found.append({
                "anchor": anchor,
                "anchor_offset": anchor_off,
                "heading_offset": line_start,
                "level": len(hm.group(1)),
                "heading": hm.group(2),
            })
    return _slice_sections(raw, found)


def _extract_anchor(lines: list[str], heading_idx: int, line_start: int) -> tuple[str, int]:
    assert heading_idx >= 2, f"gf865: heading without anchor at line {heading_idx + 1}"
    blank = lines[heading_idx - 1]
    assert blank.rstrip("\r\n") == ""
    anchor_line = lines[heading_idx - 2]
    match = MD_ANCHOR_PAT.match(anchor_line.rstrip("\r\n"))
    assert match is not None, f"gf865: missing <a id='src-...'> at line {heading_idx - 1}"
    anchor_off = line_start - len(blank.encode("utf-8")) - len(anchor_line.encode("utf-8"))
    return f"#{match.group(1)}", anchor_off


def _slice_sections(raw: bytes, headers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for idx, item in enumerate(headers):
        end = headers[idx + 1]["anchor_offset"] if idx + 1 < len(headers) else len(raw)
        result.append({
            "anchor": item["anchor"],
            "level": item["level"],
            "heading": item["heading"],
            "sha256": _sha256(raw[item["heading_offset"]:end]),
        })
    return result


def _strip_code(path: Path) -> list[str]:
    fence: str | None = None
    out: list[str] = []
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        if fm := MD_FENCE_PAT.match(raw_line):
            fence = _step_fence(fence, fm.group(1))
            continue
        if fence is None:
            out.append(MD_CODE_PAT.sub("", raw_line))
    return out


def _check_local_links(source: Path, doc_map: dict[str, dict[str, Any]]) -> None:
    for line in _strip_code(source):
        for target in MD_LINK_PAT.findall(line):
            if target.startswith(("https://", "http://")):
                continue
            name, _, frag = target.partition("#")
            dest = source if not name else source.parent / name
            assert dest.is_file(), f"gf865: broken link {target} in {source.name}"
            assert dest.resolve().parent == source.parent.resolve()
            if frag:
                _check_fragment(dest, frag, doc_map)


def _check_fragment(dest: Path, frag: str, doc_map: dict[str, dict[str, Any]]) -> None:
    doc = doc_map[dest.name]
    if dest.suffix == ".md":
        anchors = {sec["anchor"] for sec in doc["sections"]}
        assert f"#{frag}" in anchors, f"gf865: missing anchor #{frag} in {dest.name}"
    elif dest.suffix == ".tsv":
        assert frag in doc["sections"]["row_ids"], f"gf865: missing row #{frag} in {dest.name}"


def _verify_origin(name: str, doc: dict[str, Any]) -> None:
    assert doc["doc_type"] in DOC_TYPES
    assert doc["evidence_class"] in EVIDENCE_CLASSES
    if name in ARCHIVE_IMPORTS:
        src, origin_sha = ARCHIVE_IMPORTS[name]
        assert (doc["origin_commit"], doc["origin_ref"]) == (ARCHIVE, ARCHIVE_REF)
        assert (doc["source_path"], doc["origin_sha256"]) == (src, origin_sha)
    elif name in PILOT_OUTPUTS:
        src, origin_sha = PILOT_OUTPUTS[name]
        assert (doc["origin_commit"], doc["origin_ref"]) == (None, PILOT_REF)
        assert (doc["source_path"], doc["origin_sha256"]) == (src, origin_sha)
    else:
        _verify_special_origin(name, doc)


def _verify_special_origin(name: str, doc: dict[str, Any]) -> None:
    if name == "lume-v2-scenario-index.json":
        assert doc["doc_type"] == "migration_index"
        assert (doc["origin_commit"], doc["origin_ref"]) == (BASELINE, INDEX_REF)
        assert (doc["source_path"], doc["origin_sha256"]) == (name, INDEX_SHA)
    elif name == "mode2-openings.tsv":
        assert (doc["origin_commit"], doc["origin_ref"]) == (BASELINE, MAIN_REF)
        assert doc["source_path"] == "splits/manual_manifest.json"
        assert doc["origin_sha256"] == MANUAL_MANIFEST_SHA
        assert (doc["size_bytes"], doc["sha256"]) == (MODE2_TSV_SIZE, MODE2_TSV_SHA)
    elif name in AUTHOR_DOCS:
        assert (doc["origin_commit"], doc["origin_ref"]) == (None, AUTHOR_DOCS[name])
        assert (doc["source_path"], doc["origin_sha256"], doc["external"]) == (None, None, None)
    else:
        _verify_external(Path(name).stem, doc)


def _verify_external(stem: str, doc: dict[str, Any]) -> None:
    ext = doc["external"]
    assert ext is not None and ext["urls"]
    assert all(url.startswith("https://") for url in ext["urls"])
    assert (doc["origin_commit"], doc["source_path"], doc["origin_sha256"]) == (None, None, None)
    assert doc["origin_ref"].startswith("https://")
    if stem in NORM_REQUISITES:
        exp = NORM_REQUISITES[stem]
        assert doc["doc_type"] == "external_norm"
        assert exp["designation"] in ext["designation"]
        assert exp["order"] in ext["order"]
        assert ext["effective"] == exp["effective"]
        assert exp["locator"] in ext["locator"]
    else:
        doi, arxiv = PAPER_REQUISITES[stem]
        assert doc["doc_type"] == "external_paper"
        assert (ext["doi"], ext["arxiv"]) == (doi, arxiv)
        assert ext["authors"]
        if stem == "3dbag":
            assert doc["version"] == "PERS-88-3-2022"


def _copy_research(tmp_path: Path) -> Path:
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True)
    shutil.copy2(_require_file(DOCS_README), docs_dir / "README.md")
    shutil.copytree(ROOT / RESEARCH, docs_dir / "research")
    return tmp_path


def _update_file_hash(
    root: Path, filename: str, raw: bytes, rescan_md: bool = False
) -> dict[str, Any]:
    path = root / RESEARCH / filename
    path.write_bytes(raw)
    manifest = _load_manifest(root)
    doc = _docs_by_name(manifest)[filename]
    doc["size_bytes"] = len(raw)
    doc["sha256"] = _sha256(raw)
    if rescan_md:
        old_classes = {s["anchor"]: s.get("evidence_class", doc["evidence_class"])
                       for s in doc["sections"]}
        doc["sections"] = [
            {**sec, "evidence_class": old_classes.get(sec["anchor"], doc["evidence_class"])}
            for sec in _scan_markdown(path)
        ]
    _write_manifest(root, manifest)
    return manifest


def _update_md_hashes(root: Path, filename: str, new_text: str) -> dict[str, Any]:
    return _update_file_hash(root, filename, new_text.encode("utf-8"), rescan_md=True)


def _mutate_md_links(root: Path, case: str) -> None:
    links = {
        "broken_anchor_link": "physics.md#src-no-such-section",
        "missing_local_target": "gone.md",
        "link_escaping_research": "../README.md#src-состав-каталога",
        "link_to_manifest_json": "manifest.json",
        "link_to_tsv_bad_row": "styles-24x183.tsv#999",
        "link_to_json_bad_ptr": "gf862-physics-summary.json#/nope",
    }
    readme = (root / RESEARCH / "README.md").read_text(encoding="utf-8")
    _update_md_hashes(root, "README.md", f"{readme}\n[bad]({links[case]})\n")


def _mutate_markdown_case(root: Path, case: str) -> None:
    target = root / RESEARCH / "physics.md"
    text = target.read_text(encoding="utf-8")
    if case == "byte_change_no_sha":
        target.write_text(text + "\n.", encoding="utf-8")
    elif case == "stale_section_sha":
        _update_file_hash(root, "physics.md", (text + "\n.").encode("utf-8"))
    elif case == "missing_anchor":
        updated = re.sub(r'^<a id="src-[^"]+"></a>\n\n', "", text, count=1, flags=re.M)
        _update_file_hash(root, "physics.md", updated.encode("utf-8"))
    elif case == "duplicate_anchor":
        match = re.search(r'^<a id="src-[^"]+"></a>\n\n', text, flags=re.M)
        assert match is not None
        _update_file_hash(root, "physics.md", (text + "\n" + match.group(0)).encode("utf-8"))
    elif case == "orphan_anchor_in_md":
        readme = (root / RESEARCH / "README.md").read_text(encoding="utf-8")
        _update_file_hash(root, "README.md", f'{readme}\n<a id="src-orphan"></a>\n'.encode())
    else:
        _mutate_md_links(root, case)


def _mutate_doc_fields(by_name: dict[str, dict[str, Any]], case: str) -> None:
    actions: dict[str, Callable[[], None]] = {
        "bad_sha_hex": lambda: by_name["physics.md"].__setitem__("sha256", "0" * 64),
        "path_traversal": lambda: by_name["physics.md"].__setitem__(
            "path", "docs/research/../README.md"
        ),
        "external_missing_version": lambda: by_name["twister.md"].__setitem__("version", ""),
        "wrong_doc_type_for_external": lambda: by_name["twister.md"].__setitem__(
            "doc_type", "external_norm"
        ),
        "wrong_sections_variant": lambda: by_name["physics.md"].__setitem__(
            "sections", {"pointers": ["/a"]}
        ),
        "self_related_id": lambda: by_name["physics.md"].__setitem__("related_ids", ["physics"]),
        "physics_origin_sha_tampered": lambda: by_name["physics.md"].__setitem__(
            "origin_sha256", "a" * 64
        ),
        "physics_source_path_null": lambda: by_name["physics.md"].__setitem__("source_path", None),
        "twister_version_wrong": lambda: by_name["twister.md"].__setitem__("version", "wrong"),
        "index_wrong_doc_type": lambda: by_name["lume-v2-scenario-index.json"].__setitem__(
            "doc_type", "empirical_study"
        ),
        "mode2_origin_sha_tampered": lambda: by_name["mode2-openings.tsv"].__setitem__(
            "origin_sha256", "a" * 64
        ),
    }
    actions[case]()


def _mutate_doc_nested(by_name: dict[str, dict[str, Any]], case: str) -> None:
    ptrs = by_name["gf862-physics-summary.json"]["sections"]["pointers"]
    idx_ptrs = by_name["lume-v2-scenario-index.json"]["sections"]["pointers"]
    tw_ext = by_name["twister.md"]["external"]
    actions: dict[str, Callable[[], None]] = {
        "invalid_json_pointer": lambda: ptrs.__setitem__(0, "/no-such-pointer"),
        "truncated_json_pointers": lambda: by_name["lume-v2-scenario-index.json"][
            "sections"].__setitem__("pointers", ["/revision"]),
        "duplicate_json_pointer": lambda: idx_ptrs.append("/scenarios/00"),
        "invalid_calendar_date": lambda: by_name["sp-7-13130-2013.md"]["external"].__setitem__(
            "effective", "2025-13-41"),
        "bad_external_url": lambda: tw_ext.__setitem__(
            "urls", ["http://arxiv.org/abs/2609.35609v1"]),
        "extra_external_on_study": lambda: by_name["physics.md"].__setitem__(
            "external", dict(tw_ext)),
        "missing_external_on_paper": lambda: by_name["twister.md"].__setitem__("external", None),
        "external_with_origin_commit": lambda: by_name["twister.md"].__setitem__(
            "origin_commit", BASELINE),
        "physics_missing_origin_sha": lambda: by_name["physics.md"].__setitem__(
            "origin_sha256", None),
        "tsv_sections_mismatch": lambda: by_name["style-wave.tsv"]["sections"].__setitem__(
            "key", "bad"),
    }
    actions[case]()


def _mutate_manifest_doc(by_name: dict[str, dict[str, Any]], case: str) -> None:
    if case in {
        "bad_sha_hex", "path_traversal", "external_missing_version",
        "wrong_doc_type_for_external", "wrong_sections_variant", "self_related_id",
        "physics_origin_sha_tampered", "physics_source_path_null", "twister_version_wrong",
        "index_wrong_doc_type", "mode2_origin_sha_tampered",
    }:
        _mutate_doc_fields(by_name, case)
    else:
        _mutate_doc_nested(by_name, case)


def _mutate_manifest_case(root: Path, case: str) -> None:
    manifest = _load_manifest(root)
    by_name = _docs_by_name(manifest)
    if case == "non_canonical_manifest_json":
        text = json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))
        (root / MANIFEST_REL).write_text(text + "\n", encoding="utf-8")
        return
    if case == "duplicate_doc_id":
        dup = dict(by_name["physics.md"])
        dup["path"] = "docs/research/gf862-grid.md"
        manifest["documents"].append(dup)
    elif case == "case_dup_doc_path":
        dup = dict(by_name["README.md"])
        dup["id"] = "readme-dup"
        dup["path"] = "docs/research/readme.md"
        manifest["documents"].append(dup)
    elif case == "empty_manifest_documents":
        manifest["documents"] = []
    elif case == "pruned_manifest":
        manifest["documents"] = [by_name["twister.md"]]
    elif case == "bad_manifest_header":
        manifest["schema_version"] = 2
    elif case == "bad_manifest_archive":
        manifest["archive"] = "0" * 40
    else:
        _mutate_manifest_doc(by_name, case)
    _write_manifest(root, manifest)


def _shift_styles_ev(root: Path) -> None:
    lines = (root / RESEARCH / "styles-24x183.tsv").read_text(encoding="utf-8").splitlines()
    src_row = next(i for i, ln in enumerate(lines[1:], 1)
                   if ln.split("\t")[3:].count("E") >= 2)
    dst_row = next(i for i, ln in enumerate(lines[1:], 1)
                   if not {"E", "V"}.intersection(ln.split("\t")[3:]))
    s_cols, d_cols = lines[src_row].split("\t"), lines[dst_row].split("\t")
    s_idx = next(i for i in range(3, 27) if s_cols[i] == "E")
    s_cols[s_idx], d_cols[s_idx] = d_cols[s_idx], s_cols[s_idx]
    lines[src_row], lines[dst_row] = "\t".join(s_cols), "\t".join(d_cols)
    _update_file_hash(root, "styles-24x183.tsv", ("\n".join(lines) + "\n").encode())


def _mutate_fs_case(root: Path, case: str) -> None:
    if case == "extra_untracked_file":
        (root / RESEARCH / "orphan.md").write_text("x\n", encoding="utf-8")
    elif case == "subdir_untracked_file":
        sub = root / RESEARCH / "sub"
        sub.mkdir()
        (sub / "README.md").write_text("x\n", encoding="utf-8")
    elif case == "symlink_inside_research":
        (root / RESEARCH / "link.md").symlink_to(root / RESEARCH / "README.md")
    elif case == "research_dir_is_symlink":
        target = root / "real_research"
        shutil.move(str(root / RESEARCH), str(target))
        (root / RESEARCH).symlink_to(target)


def _mutate_data_case(root: Path, case: str) -> None:
    if case == "styles_ev_rows_shifted":
        _shift_styles_ev(root)
    elif case in {"styles_cell_e_to_h", "styles_bad_header"}:
        old, new = ("\tE\t", "\tH\t") if case == "styles_cell_e_to_h" else ("label", "lbl")
        raw = (root / RESEARCH / "styles-24x183.tsv").read_text(encoding="utf-8")
        _update_file_hash(root, "styles-24x183.tsv", raw.replace(old, new, 1).encode())
    elif case == "styles_duplicate_item":
        lines = (root / RESEARCH / "styles-24x183.tsv").read_text(encoding="utf-8").splitlines()
        dup = ("\n".join([*lines, lines[1]]) + "\n").encode()
        _update_file_hash(root, "styles-24x183.tsv", dup)
    elif case == "tsv_wrong_shape":
        lines = (root / RESEARCH / "style-wave.tsv").read_text(encoding="utf-8").splitlines()[:-1]
        _update_file_hash(root, "style-wave.tsv", ("\n".join(lines) + "\n").encode())
    else:
        _mutate_json_or_mode2(root, case)


def _mutate_json_or_mode2(root: Path, case: str) -> None:
    if case == "scenario_end_shifted":
        path = root / RESEARCH / "lume-v2-scenario-index.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["scenarios"][0]["end"] += 1
        _update_file_hash(root, path.name, json.dumps(data, ensure_ascii=False).encode("utf-8"))
    elif case == "origin_sha_mismatch_byte_copy":
        path = root / RESEARCH / "gf862-physics-summary.json"
        raw = path.read_text(encoding="utf-8").replace("289576", "289575", 1)
        _update_file_hash(root, path.name, raw.encode("utf-8"))
    elif case == "mode2_tsv_value_corrupted":
        path = root / RESEARCH / "mode2-openings.tsv"
        raw = path.read_text(encoding="utf-8").replace("3.100093109869646", "3.10", 1)
        _update_file_hash(root, path.name, raw.encode("utf-8"))


def _mutate_fs_or_data_case(root: Path, case: str) -> None:
    if case in {
        "extra_untracked_file", "subdir_untracked_file",
        "symlink_inside_research", "research_dir_is_symlink",
    }:
        _mutate_fs_case(root, case)
    else:
        _mutate_data_case(root, case)


MUTATIONS: dict[str, Callable[[Path, str], None]] = {
    "byte_change_no_sha": _mutate_markdown_case,
    "stale_section_sha": _mutate_markdown_case,
    "missing_anchor": _mutate_markdown_case,
    "duplicate_anchor": _mutate_markdown_case,
    "broken_anchor_link": _mutate_markdown_case,
    "missing_local_target": _mutate_markdown_case,
    "link_escaping_research": _mutate_markdown_case,
    "link_to_manifest_json": _mutate_markdown_case,
    "link_to_tsv_bad_row": _mutate_markdown_case,
    "link_to_json_bad_ptr": _mutate_markdown_case,
    "orphan_anchor_in_md": _mutate_markdown_case,
    "bad_sha_hex": _mutate_manifest_case,
    "path_traversal": _mutate_manifest_case,
    "duplicate_doc_id": _mutate_manifest_case,
    "case_dup_doc_path": _mutate_manifest_case,
    "external_missing_version": _mutate_manifest_case,
    "invalid_json_pointer": _mutate_manifest_case,
    "empty_manifest_documents": _mutate_manifest_case,
    "truncated_json_pointers": _mutate_manifest_case,
    "duplicate_json_pointer": _mutate_manifest_case,
    "invalid_calendar_date": _mutate_manifest_case,
    "wrong_doc_type_for_external": _mutate_manifest_case,
    "wrong_sections_variant": _mutate_manifest_case,
    "pruned_manifest": _mutate_manifest_case,
    "non_canonical_manifest_json": _mutate_manifest_case,
    "bad_manifest_header": _mutate_manifest_case,
    "bad_manifest_archive": _mutate_manifest_case,
    "self_related_id": _mutate_manifest_case,
    "bad_external_url": _mutate_manifest_case,
    "extra_external_on_study": _mutate_manifest_case,
    "missing_external_on_paper": _mutate_manifest_case,
    "external_with_origin_commit": _mutate_manifest_case,
    "physics_missing_origin_sha": _mutate_manifest_case,
    "physics_origin_sha_tampered": _mutate_manifest_case,
    "physics_source_path_null": _mutate_manifest_case,
    "twister_version_wrong": _mutate_manifest_case,
    "index_wrong_doc_type": _mutate_manifest_case,
    "mode2_origin_sha_tampered": _mutate_manifest_case,
    "tsv_sections_mismatch": _mutate_manifest_case,
    "extra_untracked_file": _mutate_fs_or_data_case,
    "subdir_untracked_file": _mutate_fs_or_data_case,
    "symlink_inside_research": _mutate_fs_or_data_case,
    "research_dir_is_symlink": _mutate_fs_or_data_case,
    "styles_cell_e_to_h": _mutate_fs_or_data_case,
    "styles_duplicate_item": _mutate_fs_or_data_case,
    "styles_bad_header": _mutate_fs_or_data_case,
    "styles_ev_rows_shifted": _mutate_fs_or_data_case,
    "tsv_wrong_shape": _mutate_fs_or_data_case,
    "scenario_end_shifted": _mutate_fs_or_data_case,
    "origin_sha_mismatch_byte_copy": _mutate_fs_or_data_case,
    "mode2_tsv_value_corrupted": _mutate_fs_or_data_case,
}


def _git_show_spec(spec: str) -> list[str]:
    proc = subprocess.run(  # noqa: S603 — фиксированная команда git show по полному SHA
        ["git", "show", f"{BASELINE}:openspec/specs/{spec}/spec.md"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.splitlines()


def test_registered_and_complete() -> None:
    readme = _require_file(DOCS_README).read_text(encoding="utf-8")
    assert "[research/](research/README.md)" in readme
    research_readme = _require_file(RESEARCH / "README.md").read_text(encoding="utf-8")
    assert "[проверено:" in research_readme
    manifest = _load_manifest()
    disk = {p.relative_to(ROOT / RESEARCH).as_posix()
            for p in (ROOT / RESEARCH).rglob("*") if p.is_file()}
    assert disk == EXPECTED_FILES | {"manifest.json"}
    assert {Path(doc["path"]).relative_to(RESEARCH).as_posix()
            for doc in manifest["documents"]} == EXPECTED_FILES
    ids = [doc["id"] for doc in manifest["documents"]]
    assert ids == sorted(ids) and len(ids) == len(set(ids)) == 53


def test_every_digest_and_origin() -> None:
    manifest = _load_manifest()
    by_name = _docs_by_name(manifest)
    for name in sorted(EXPECTED_FILES):
        doc = by_name[name]
        raw = _require_file(Path(doc["path"])).read_bytes()
        assert doc["size_bytes"] == len(raw) and len(raw) > 0
        assert doc["sha256"] == _sha256(raw)
        _verify_origin(name, doc)
        if name in PILOT_OUTPUTS or name == "lume-v2-scenario-index.json":
            assert doc["sha256"] == doc["origin_sha256"]
        if name in ARCHIVE_IMPORTS and not name.endswith(".md"):
            assert doc["sha256"] == doc["origin_sha256"]


def _verify_one_md(name: str, by_name: dict[str, dict[str, Any]], tool: Any) -> int:
    path = _require_file(RESEARCH / name)
    sections = _scan_markdown(path)
    manifest_secs = by_name[name]["sections"]
    assert len(sections) == len(manifest_secs)
    for expected, actual in zip(sections, manifest_secs, strict=True):
        assert actual["evidence_class"] in EVIDENCE_CLASSES, f"gf865: missing class in {name}"
        assert expected == {k: actual[k] for k in ("anchor", "level", "heading", "sha256")}
    spans = tool.parse_markdown_spans(path)
    raw = path.read_bytes()
    assert len(spans) == len(sections)
    for span, expected in zip(spans, sections, strict=True):
        assert span.anchor == expected["anchor"]
        assert _sha256(raw[span.body_start:span.body_end]) == expected["sha256"]
    assert len({s["anchor"] for s in sections}) == len(sections)
    _check_local_links(path, by_name)
    return len(sections) if name in ARCHIVE_IMPORTS else 0


def test_heading_anchors_and_links(monkeypatch: pytest.MonkeyPatch) -> None:
    by_name = _docs_by_name(_load_manifest())
    tool = _load_tool("tools.research_manifest")
    md_names = sorted(name for name in EXPECTED_FILES if name.endswith(".md"))
    assert sum(_verify_one_md(name, by_name, tool) for name in md_names) == 114
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    context_check = importlib.import_module("context_check")
    cfg = json.loads((ROOT / "tools/context_check.json").read_text(encoding="utf-8"))
    cfg["docs"] = [*cfg["docs"], "docs/research/**/*.md"]
    assert context_check.dead_paths(ROOT, cfg) == []


def test_section_evidence_classes() -> None:
    manifest = _load_manifest()
    by_name = _docs_by_name(manifest)
    tool = _load_tool("tools.research_manifest")
    for name in sorted(n for n in EXPECTED_FILES if n.endswith(".md")):
        path = _require_file(RESEARCH / name)
        raw = path.read_bytes()
        cls_map = {s["anchor"]: s["evidence_class"] for s in by_name[name]["sections"]}
        for span in tool.parse_markdown_spans(path):
            body = raw[span.body_start:span.body_end].decode("utf-8").lower()
            if "не проверено" in body:
                got = cls_map[span.anchor]
                assert got == "hypothesis", f"{name}{span.anchor} must be hypothesis"
    gost_secs = by_name["gost-r-21-101-2026.md"]["sections"]
    gost_cls = {s["anchor"]: s["evidence_class"] for s in gost_secs}
    assert gost_cls["#src-ограничения-применимости"] == "engineering_decision"
    m2_cls = {s["anchor"]: s["evidence_class"] for s in by_name["mode2-method.md"]["sections"]}
    assert m2_cls["#src-контрольные-результаты"] == "proven_fact"
    rm_cls = {s["anchor"]: s["evidence_class"] for s in by_name["README.md"]["sections"]}
    assert rm_cls["#src-ключевые-проверенные-числа"] == "proven_fact"


def test_styles_cells_and_keys() -> None:
    header, rows = _read_tsv(_require_file(RESEARCH / "styles-24x183.tsv"))
    assert header == ["item", "label", "G", *(str(i) for i in range(1, 25))]
    assert [row[0] for row in rows] == [str(i) for i in range(1, 184)]
    assert all(len(row) == 27 for row in rows)
    counts = Counter(cell for row in rows for cell in row[3:])
    assert counts == {"E": 99, "V": 11, "H": 57, "?": 4225}
    assert sum(counts.values()) == 4392
    assert sum(1 for row in rows if not {"E", "V"}.intersection(row[3:])) == 120
    lit_h, lit_r = _read_tsv(_require_file(RESEARCH / "style-literature.tsv"))
    wave_h, wave_r = _read_tsv(_require_file(RESEARCH / "style-wave.tsv"))
    src_h, src_r = _read_tsv(_require_file(RESEARCH / "evidence-sources.tsv"))
    assert (len(lit_h), len(lit_r)) == (14, 24)
    assert (len(wave_h), len(wave_r)) == (14, 24)
    assert (len(src_h), len(src_r)) == (5, 239)


def test_scenario_index_matches_baseline() -> None:
    path = _require_file(RESEARCH / "lume-v2-scenario-index.json")
    assert _sha256(path.read_bytes()) == INDEX_SHA
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["revision"] == BASELINE
    scenarios = data["scenarios"]
    assert len(scenarios) == 406
    assert len({(s["spec"], s["requirement"]) for s in scenarios}) == 198
    assert len({(s["spec"], s["requirement"], s["scenario"]) for s in scenarios}) == 406
    assert len({(s["source"], s["line"]) for s in scenarios}) == 406
    assert dict(Counter(s["spec"] for s in scenarios)) == SPEC_COUNTS
    lines_by_spec = {spec: _git_show_spec(spec) for spec in SPEC_COUNTS}
    for scn in scenarios:
        lines = lines_by_spec[scn["spec"]]
        assert 1 <= scn["requirement_line"] < scn["line"] <= scn["end"] <= len(lines)
        assert lines[scn["requirement_line"] - 1] == f"### Requirement: {scn['requirement']}"
        assert lines[scn["line"] - 1] == f"#### Scenario: {scn['scenario']}"
        chunk = "\n".join(lines[scn["line"] - 1:scn["end"]]).encode("utf-8")
        assert _sha256(chunk) == scn["sha256"]


def test_mode2_widths_and_coordinates() -> None:
    path = _require_file(RESEARCH / "mode2-openings.tsv")
    raw = path.read_bytes()
    assert (len(raw), _sha256(raw)) == (MODE2_TSV_SIZE, MODE2_TSV_SHA)
    header, raw_rows = _read_tsv(path)
    assert header == ["id", "house", "side", "ordinal", "kind", "x_m", "width_m"]
    rows = [dict(zip(header, r, strict=True)) for r in raw_rows]
    assert len(rows) == 577
    assert len({r["house"] for r in rows}) == 67
    assert len({r["id"] for r in rows}) == 577
    mode2 = _load_tool("tools.research_mode2")
    assert mode2.main(["--check", "--root", str(ROOT)]) == 0
    mm = mode2.measure_openings(rows, Decimal("0.001"))
    um = mode2.measure_openings(rows, Decimal("0.000001"))
    for group, (total, w_mm, w_um, x_mm, x_um) in MODE2_EXPECTED.items():
        assert (mm[group]["total"], mm[group]["width_off"], mm[group]["x_off"]) == (
            total, w_mm, x_mm
        )
        assert (um[group]["total"], um[group]["width_off"], um[group]["x_off"]) == (
            total, w_um, x_um
        )


@pytest.mark.slow
def test_mode2_from_markup_matches_tsv() -> None:
    _require_file(RESEARCH / "mode2-openings.tsv")
    mode2 = _load_tool("tools.research_mode2")
    assert mode2.main(["--from-markup", "--check", "--root", str(ROOT)]) == 0


@pytest.mark.slow
def test_mode2_write_atomic_on_failure_and_success(tmp_path: Path) -> None:
    mode2 = _load_tool("tools.research_mode2")
    copy_root = tmp_path / "m2"
    (copy_root / "splits").mkdir(parents=True)
    (copy_root / RESEARCH).mkdir(parents=True)
    shutil.copy2(ROOT / "splits/manual_manifest.json", copy_root / "splits/manual_manifest.json")
    shutil.copytree(ROOT / "markup", copy_root / "markup")
    tsv_copy = copy_root / RESEARCH / "mode2-openings.tsv"
    orig_bytes = (ROOT / RESEARCH / "mode2-openings.tsv").read_bytes()
    tsv_copy.write_bytes(orig_bytes)
    manifest = json.loads((copy_root / "splits/manual_manifest.json").read_text(encoding="utf-8"))
    del manifest["houses"]["st-100804"]
    (copy_root / "splits/manual_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert mode2.main(["--from-markup", "--write", "--root", str(copy_root)]) == 1
    assert tsv_copy.read_bytes() == orig_bytes
    shutil.copy2(ROOT / "splits/manual_manifest.json", copy_root / "splits/manual_manifest.json")
    assert mode2.main(["--from-markup", "--write", "--root", str(copy_root)]) == 0
    assert _sha256(tsv_copy.read_bytes()) == MODE2_TSV_SHA
    assert mode2.main(["--write", "--root", str(copy_root)]) == 2
    tsv_copy.write_text("bad\theader\n", encoding="utf-8")
    assert mode2.main(["--check", "--root", str(copy_root)]) == 1
    tsv_copy.write_text(orig_bytes.decode("utf-8").replace("3.100093109869646", "3.10"),
                        encoding="utf-8")
    assert mode2.main(["--from-markup", "--check", "--root", str(copy_root)]) == 1
    assert mode2.main(["--check", "--root", str(copy_root)]) == 1


def test_mode2_boundary_and_invalid_values() -> None:
    mode2 = _load_tool("tools.research_mode2")
    eps = Decimal("0.001")
    rows = [
        {"kind": OpeningKind.WINDOW.value, "x_m": "1.000", "width_m": "1.200"},
        {"kind": OpeningKind.DOOR.value, "x_m": "1.001", "width_m": "1.201"},
        {"kind": OpeningKind.ENTRANCE.value, "x_m": "1.001001", "width_m": "1.201001"},
    ]
    res = mode2.measure_openings(rows, eps)
    assert res[OpeningKind.WINDOW.value] == {"total": 1, "width_off": 0, "x_off": 0}
    assert res[OpeningKind.DOOR.value] == {"total": 1, "width_off": 0, "x_off": 0}
    assert res[OpeningKind.ENTRANCE.value] == {"total": 1, "width_off": 1, "x_off": 1}
    assert res["all"] == {"total": 3, "width_off": 1, "x_off": 1}
    for bad_rows, bad_eps in [
        ([], eps),
        (rows, Decimal("-0.001")),
        ([{"kind": OpeningKind.WINDOW.value, "x_m": "abc", "width_m": "1.0"}], eps),
        ([{"kind": OpeningKind.WINDOW.value, "x_m": "NaN", "width_m": "1.0"}], eps),
        ([{"kind": OpeningKind.WINDOW.value, "x_m": "1.0", "width_m": "0"}], eps),
    ]:
        with pytest.raises(ValueError):
            mode2.measure_openings(bad_rows, bad_eps)


def test_mode2_cli_error_paths(tmp_path: Path) -> None:
    mode2 = _load_tool("tools.research_mode2")
    assert mode2.main(["--unknown-flag"]) == 2
    bad_root = tmp_path / "bad_m2"
    (bad_root / "splits").mkdir(parents=True)
    (bad_root / "markup/stroim").mkdir(parents=True)
    entry = {"split": "train", "sha256": "0" * 64}
    (bad_root / "splits/manual_manifest.json").write_text(
        json.dumps({"houses": {"st-1": entry}}), encoding="utf-8"
    )
    assert mode2.main(["--from-markup", "--write", "--root", str(bad_root)]) == 1
    (bad_root / "markup/stroim/st-1.toml").write_text("x = 1\n", encoding="utf-8")
    assert mode2.main(["--from-markup", "--write", "--root", str(bad_root)]) == 1


@pytest.mark.slow
def test_check_is_read_only_and_build_reproducible(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _require_file(MANIFEST_REL)
    tool = _load_tool("tools.research_manifest")
    copy_root = _copy_research(tmp_path)
    before = {p: p.read_bytes() for p in sorted((copy_root / RESEARCH).rglob("*")) if p.is_file()}
    assert tool.main(["--check", "--root", str(copy_root)]) == 0
    out_first = capsys.readouterr().out
    assert "sha256 53/53 (100%)" in out_first
    assert "anchors=" in out_first and "scenarios=406" in out_first
    assert tool.main(["--check", "--root", str(copy_root)]) == 0
    after_check = {
        p: p.read_bytes() for p in sorted((copy_root / RESEARCH).rglob("*")) if p.is_file()
    }
    assert before == after_check
    assert tool.main(["--build", "--root", str(copy_root)]) == 0
    first_build = (copy_root / MANIFEST_REL).read_bytes()
    assert tool.main(["--build", "--root", str(copy_root)]) == 0
    second_build = (copy_root / MANIFEST_REL).read_bytes()
    assert first_build == second_build


def _verified_copy(tmp_path: Path) -> tuple[Any, Path]:
    _require_file(MANIFEST_REL)
    tool = _load_tool("tools.research_manifest")
    assert tool.main(["--check", "--root", str(ROOT)]) == 0
    return tool, _copy_research(tmp_path)


def test_fenced_code_heading_is_ignored(tmp_path: Path) -> None:
    tool, copy_root = _verified_copy(tmp_path)
    text = (copy_root / RESEARCH / "mode2-method.md").read_text(encoding="utf-8")
    _update_md_hashes(copy_root, "mode2-method.md", text + "\n```md\n# Fake heading\n```\n")
    assert tool.main(["--check", "--root", str(copy_root)]) == 0


def _assert_both_reject(tool: Any, copy_root: Path) -> None:
    mutated = (copy_root / MANIFEST_REL).read_bytes()
    assert tool.main(["--check", "--root", str(copy_root)]) == 1
    assert tool.main(["--build", "--root", str(copy_root)]) == 1
    assert (copy_root / MANIFEST_REL).read_bytes() == mutated


def test_archive_md_rehashed_rejected_by_check_and_build(tmp_path: Path) -> None:
    tool, copy_root = _verified_copy(tmp_path)
    phys = copy_root / RESEARCH / "physics.md"
    old_text = phys.read_text(encoding="utf-8")
    new_text = old_text.replace("всех 213", "всех 214", 1)
    assert new_text != old_text
    _update_md_hashes(copy_root, "physics.md", new_text)
    _assert_both_reject(tool, copy_root)


@pytest.mark.parametrize(
    ("filename", "field", "value"),
    [
        ("physics.md", "origin_commit", "a" * 40),
        ("styles-24x183.tsv", "origin_commit", "a" * 40),
        ("physics.md", "version", "wrong"),
        ("styles-24x183.tsv", "version", "wrong"),
        ("gf862-physics-summary.json", "version", "wrong"),
    ],
)
def test_origin_and_version_tamper_rejected_by_check_and_build(
    tmp_path: Path, filename: str, field: str, value: str
) -> None:
    tool, copy_root = _verified_copy(tmp_path)
    manifest = _load_manifest(copy_root)
    _docs_by_name(manifest)[filename][field] = value
    _write_manifest(copy_root, manifest)
    _assert_both_reject(tool, copy_root)


def test_build_rejects_dropped_anchor_and_origin_change(tmp_path: Path) -> None:
    tool, copy_root = _verified_copy(tmp_path)
    method = copy_root / RESEARCH / "mode2-method.md"
    method.write_text(method.read_text(encoding="utf-8").split('<a id="src-воспроизведение">')[0],
                      encoding="utf-8")
    assert tool.main(["--build", "--root", str(copy_root)]) == 1
    clean_root = _copy_research(tmp_path / "clean2")
    phys = clean_root / RESEARCH / "gf862-physics-summary.json"
    phys.write_text(phys.read_text(encoding="utf-8").replace("289576", "289575", 1),
                    encoding="utf-8")
    assert tool.main(["--build", "--root", str(clean_root)]) == 1


def test_build_rejects_archive_md_and_orphan_anchor(tmp_path: Path) -> None:
    tool, copy_root = _verified_copy(tmp_path)
    orig_manifest = (copy_root / MANIFEST_REL).read_bytes()
    phys = copy_root / RESEARCH / "physics.md"
    phys.write_text(phys.read_text(encoding="utf-8").replace("всех 213", "всех 214", 1),
                    encoding="utf-8")
    assert tool.main(["--build", "--root", str(copy_root)]) == 1
    assert tool.main(["--check", "--root", str(copy_root)]) == 1
    assert (copy_root / MANIFEST_REL).read_bytes() == orig_manifest
    orphan_root = _copy_research(tmp_path / "orphan")
    rm = orphan_root / RESEARCH / "README.md"
    rm.write_text(rm.read_text(encoding="utf-8") + '\n<a id="src-orphan"></a>\n', encoding="utf-8")
    assert tool.main(["--build", "--root", str(orphan_root)]) == 1


def test_manifest_cli_json_and_pointer_errors(tmp_path: Path) -> None:
    tool = _load_tool("tools.research_manifest")
    assert tool.main(["--unknown-flag"]) == 2
    assert tool.main(["--check", "--build"]) == 2
    bad_json = tmp_path / "dup.json"
    for payload in ('{"a": 1, "a": 2}', '{"a": NaN}'):
        bad_json.write_text(payload, encoding="utf-8")
        with pytest.raises(ValueError):
            tool.load_json_strict(bad_json)
    assert tool.resolve_pointer({"a": [7]}, "/a/0") == 7
    for doc, ptr in [({"a": 1}, "no-slash"), ({"a": [1]}, "/a/00"),
                     ({"a": []}, "/a/0"), ({"a": 1}, "/missing")]:
        with pytest.raises(ValueError):
            tool.resolve_pointer(doc, ptr)


def test_manifest_md_tsv_and_schema_errors(tmp_path: Path) -> None:
    tool = _load_tool("tools.research_manifest")
    bad_md = tmp_path / "bad.md"
    for text in ("# Heading\n", "<a id='bad'></a>\n\n# Heading\n",
                 '<a id="src-x"></a>\n\n# A\n\n<a id="src-x"></a>\n\n# B\n'):
        bad_md.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            tool.parse_markdown_spans(bad_md)
    bad_tsv = tmp_path / "bad.tsv"
    for text in ("", "id\tval\n1\n", "id\tval\n1\ta\n1\tb\n"):
        bad_tsv.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            tool.scan_tsv(bad_tsv, "id")
    manifest = _load_manifest()
    by_name = _docs_by_name(manifest)
    bad_tsv_rec = dict(by_name["style-wave.tsv"], doc_type="empirical_study")
    bad_json_rec = dict(by_name["gf862-physics-summary.json"], doc_type="catalog_tsv")
    for rec in (bad_tsv_rec, bad_json_rec):
        with pytest.raises(ValueError):
            tool.DocumentRecord.model_validate(rec)


@pytest.mark.parametrize("case", tuple(MUTATIONS))
def test_rejects_mutation(tmp_path: Path, case: str) -> None:
    tool, copy_root = _verified_copy(tmp_path)
    MUTATIONS[case](copy_root, case)
    assert tool.main(["--check", "--root", str(copy_root)]) == 1

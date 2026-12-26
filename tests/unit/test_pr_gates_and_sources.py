"""Красные тесты PR-гейтов (`lume/`, `RedManifest`), ссылок `docs/research/` и `EXTERNAL_PINNED`."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT / "tools"
for entry in (str(ROOT), str(TOOLS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from tools import pr_red_gate, pr_spec_gate, research_manifest, source_check  # noqa: E402

RESEARCH_REL = Path("docs/research")
MANIFEST_REL = RESEARCH_REL / "manifest.json"
SPEC_REL = Path("openspec/specs/login/spec.md")
SOURCE_MAP_REL = Path("openspec/source-map.md")
PHYSICS_ANCHOR = "docs/research/physics.md#src-границы-доказательства"
NORM_ANCHOR = "docs/research/sp-7-13130-2013.md#src-проверенные-положения-п-5-10"
HYP_ANCHOR = "docs/research/mode2-method.md#src-границы-и-историческая-справка"
STYLES_ROW = "docs/research/styles-24x183.tsv#1"
MODE2_ROW = "docs/research/mode2-openings.tsv#st-100804-1-1"
PHYS_PTR = "docs/research/gf862-physics-summary.json#/counts"
EXTRA_REQ = "\n### Requirement: Проверка\nСистема MUST.\n\n**Источник:** {source}\n"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _write(root: Path, rel: str, text: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _commit(root: Path, message: str) -> str:
    pr_red_gate.git(root, "add", "-A")
    pr_red_gate.git(
        root, "-c", "user.name=tester", "-c", "user.email=tester@example", "commit", "-m", message
    )
    return pr_red_gate.git(root, "rev-parse", "HEAD").strip()


def _init_git(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    pr_red_gate.git(root, "init")


def _capture_gate(root: Path, refs: tuple[str, str], title: str, manifest: Path | None) -> tuple:
    lines: list[str] = []
    base, head = refs
    code = pr_red_gate.gate(root, base, head, title, lines.append, red_manifest=manifest)
    return code, "\n".join(lines)


def _setup_lume_red_repo(root: Path, test_body: str | None = None) -> dict[str, Any]:
    _init_git(root)
    _write(root, "pyproject.toml", '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    _write(root, "tests/conftest.py", "# базовый conftest\n")
    _write(root, "tests/data.json", '{"v": 1}\n')
    _write(root, "genfacade/__init__.py", "")
    base = _commit(root, "base")
    body = test_body or (
        "from lume.foo import double\n\n\ndef test_double():\n    assert double(3) == 6\n"
    )
    test_rel = "tests/unit/test_foo.py"
    _write(root, test_rel, body)
    red = _commit(root, "test: red lume")
    manifest = {
        "base_sha": base,
        "red_commit_sha": red,
        "nodeids": [f"{test_rel}::test_double"],
        "test_sha256": {test_rel: _sha256_file(root / test_rel)},
        "conftest_hashes": {"tests/conftest.py": _sha256_file(root / "tests/conftest.py")},
        "fixture_hashes": {"tests/data.json": _sha256_file(root / "tests/data.json")},
        "expected_failure_markers": {
            f"{test_rel}::test_double": "ModuleNotFoundError: No module named 'lume'"
        },
    }
    return {"base": base, "red": red, "test_rel": test_rel, "manifest": manifest}


def _add_lume_green(root: Path) -> str:
    _write(root, "lume/__init__.py", "")
    _write(root, "lume/foo.py", "def double(value):\n    return value * 2\n")
    return _commit(root, "feat(lume): double")


def _write_manifest(root: Path, payload: Any) -> Path:
    path = root.parent / f"{root.name}-red-manifest.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _run_lume_gate(root: Path, info: dict[str, Any], title: str) -> tuple[int, str]:
    head = _add_lume_green(root)
    manifest_path = _write_manifest(root, info["manifest"])
    return _capture_gate(root, (info["base"], head), title, manifest_path)


def _setup_research_project(root: Path, extra_source: str | None = None) -> Path:
    source_check.make_project(root)
    shutil.copytree(ROOT / RESEARCH_REL, root / RESEARCH_REL)
    if extra_source is not None:
        spec_path = root / SPEC_REL
        spec_path.write_text(
            spec_path.read_text(encoding="utf-8") + EXTRA_REQ.format(source=extra_source),
            encoding="utf-8",
        )
        map_path = root / SOURCE_MAP_REL
        map_text = map_path.read_text(encoding="utf-8").replace("| — | 3 |", "| — | 4 |", 1)
        map_path.write_text(map_text, encoding="utf-8")
    return root


def _save_research_manifest(root: Path, data: dict[str, Any]) -> None:
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    (root / MANIFEST_REL).write_text(text + "\n", encoding="utf-8")


def _rehash_doc(root: Path, filename: str, raw: bytes, rescan_sections: bool) -> None:
    target = root / RESEARCH_REL / filename
    target.write_bytes(raw)
    data = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))
    doc = next(item for item in data["documents"] if Path(item["path"]).name == filename)
    doc["size_bytes"] = len(raw)
    doc["sha256"] = _sha256_bytes(raw)
    if rescan_sections:
        classes = {sec["anchor"]: research_manifest.EvidenceClass(sec["evidence_class"])
                   for sec in doc["sections"]}
        default_cls = research_manifest.EvidenceClass(doc["evidence_class"])
        doc["sections"] = research_manifest.scan_markdown(
            target, classes=classes, default_class=default_cls
        )
    _save_research_manifest(root, data)


def _setup_genfacade_red_green(root: Path) -> dict[str, Any]:
    _init_git(root)
    _write(root, "pyproject.toml", '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    _write(root, "genfacade/__init__.py", "")
    _write(root, "genfacade/calc.py", "def value():\n    return 1\n")
    base = _commit(root, "base")
    test_rel = "tests/unit/test_calc.py"
    body = "from genfacade.calc import value\n\n\ndef test_val():\n    assert value() == 2\n"
    _write(root, test_rel, body)
    red = _commit(root, "test: red calc")
    _write(root, "genfacade/calc.py", "def value():\n    return 2\n")
    head = _commit(root, "feat: calc")
    manifest = {
        "base_sha": base,
        "red_commit_sha": red,
        "nodeids": [f"{test_rel}::test_val"],
        "test_sha256": {test_rel: _sha256_file(root / test_rel)},
        "expected_failure_markers": {f"{test_rel}::test_val": "AssertionError"},
    }
    return {"base": base, "red": red, "head": head, "manifest": manifest}


# --------------------------------------------------------------------------- pr_red_gate.py


def test_red_gate_prefixes_and_verify_symbol() -> None:
    assert "genfacade/" in pr_red_gate.CODE_PREFIXES
    assert "lume/" in pr_red_gate.CODE_PREFIXES
    assert "tools/" in pr_red_gate.CODE_PREFIXES
    assert callable(getattr(pr_red_gate, "verify_red_manifest", None))


def test_red_gate_changes_uses_acdmr_for_lume(tmp_path: Path) -> None:
    root = tmp_path / "acdmr"
    _init_git(root)
    _write(root, "lume/old.py", "x = 1\n")
    _write(root, "lume/keep.py", "y = 2\n")
    base = _commit(root, "base")
    pr_red_gate.git(root, "rm", "lume/old.py")
    pr_red_gate.git(root, "mv", "lume/keep.py", "lume/moved.py")
    head = _commit(root, "refactor: move and remove")
    found = pr_red_gate.changes(root, base, head)
    assert "lume/old.py" in found.files
    assert "lume/moved.py" in found.files
    assert found.code is True


def test_red_gate_rejects_real_import_error_on_base(tmp_path: Path) -> None:
    root = tmp_path / "broken_import"
    _init_git(root)
    _write(root, "genfacade/__init__.py", "")
    _write(root, "genfacade/ok.py", "def ok():\n    return 1\n")
    base = _commit(root, "base")
    _write(root, "genfacade/ok.py", "def ok():\n    return 2\n")
    bad_body = "from genfacade.missing_mod import nope\n\n\ndef test_x():\n    assert nope\n"
    _write(root, "tests/test_bad.py", bad_body)
    head = _commit(root, "feat: broken import")
    lines: list[str] = []
    code = pr_red_gate.gate(root, base, head, "feat: сломанный импорт", lines.append)
    output = "\n".join(lines)
    assert code == 1
    assert "pytest на базе завершился с кодом 2" in output
    assert "ожидался код 1" in output


@pytest.mark.parametrize("fake_rc", [2, 3, 4])
def test_red_gate_rejects_non_one_exit_codes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_rc: int
) -> None:
    root = tmp_path / f"rc_{fake_rc}"
    base, head = pr_red_gate.make_repo(root, "test_case.py", 2, "")
    monkeypatch.setattr(pr_red_gate, "run_pytest", lambda _tree, _tests: fake_rc)
    lines: list[str] = []
    code = pr_red_gate.gate(root, base, head, "feat: проверка кода выхода", lines.append)
    output = "\n".join(lines)
    assert code == 1
    assert f"pytest на базе завершился с кодом {fake_rc} (ожидался код 1)" in output


def test_red_gate_rejects_green_tests(tmp_path: Path) -> None:
    green_root = tmp_path / "green"
    extra = "def extra():\n    return 2"
    base_g, head_g = pr_red_gate.make_repo(green_root, "test_green.py", 1, extra)
    assert pr_red_gate.gate(green_root, base_g, head_g, "feat: зелёный") == 1


def test_red_gate_rejects_empty_tests(tmp_path: Path) -> None:
    empty_root = tmp_path / "empty"
    base_e, _head_e = pr_red_gate.make_repo(empty_root, "test_empty.py", 1, "")
    _write(empty_root, "tests/test_empty.py", "# пустой файл\n")
    head_e = _commit(empty_root, "empty test")
    assert pr_red_gate.gate(empty_root, base_e, head_e, "feat: пустой") == 1


def test_red_gate_lume_red_to_green_with_manifest(tmp_path: Path) -> None:
    root = tmp_path / "lume_ok"
    info = _setup_lume_red_repo(root)
    code, output = _run_lume_gate(root, info, "feat(lume): новый модуль")
    assert code == 0, output


def test_red_gate_genfacade_red_to_green_with_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "gf_ok"
    info = _setup_genfacade_red_green(root)
    manifest_path = _write_manifest(root, info["manifest"])
    monkeypatch.chdir(root)
    argv = [
        "pr_red_gate.py", "--base", info["base"], "--head", info["head"],
        "--title", "feat: calc", "--red-manifest", str(manifest_path),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    assert pr_red_gate.main() == 0


def test_red_gate_rejects_test_edit_after_red(tmp_path: Path) -> None:
    root = tmp_path / "tamper_test"
    info = _setup_lume_red_repo(root)
    edited = "from lume.foo import double\n\n\ndef test_double():\n    assert True\n"
    _write(root, info["test_rel"], edited)
    code, _output = _run_lume_gate(root, info, "feat(lume): правка теста")
    assert code == 1


def test_red_gate_rejects_conftest_edit_after_red(tmp_path: Path) -> None:
    root = tmp_path / "tamper_conftest"
    info = _setup_lume_red_repo(root)
    _write(root, "tests/conftest.py", "# изменённый conftest\n")
    code, _output = _run_lume_gate(root, info, "feat(lume): conftest")
    assert code == 1


def test_red_gate_rejects_pytest_ini_edit_after_red(tmp_path: Path) -> None:
    root = tmp_path / "tamper_ini"
    info = _setup_lume_red_repo(root)
    ini = '[tool.pytest.ini_options]\ntestpaths = ["tests"]\naddopts = "-q"\n'
    _write(root, "pyproject.toml", ini)
    code, _output = _run_lume_gate(root, info, "feat(lume): ini")
    assert code == 1


@pytest.mark.parametrize("marker", ["@pytest.mark.skip(reason='off')", "@pytest.mark.xfail"])
def test_red_gate_rejects_skip_and_xfail_markers(tmp_path: Path, marker: str) -> None:
    root = tmp_path / "marker_case"
    body = (
        f"import pytest\nfrom lume.foo import double\n\n\n"
        f"{marker}\ndef test_double():\n    assert double(3) == 6\n"
    )
    info = _setup_lume_red_repo(root, test_body=body)
    code, _output = _run_lume_gate(root, info, "feat(lume): marker")
    assert code == 1


def test_red_gate_rejects_non_ancestor_red_commit(tmp_path: Path) -> None:
    root = tmp_path / "non_ancestor"
    info = _setup_lume_red_repo(root)
    pr_red_gate.git(root, "checkout", "-b", "other", info["base"])
    same = "from lume.foo import double\n\n\ndef test_double():\n    assert double(3) == 6\n"
    _write(root, info["test_rel"], same)
    code, _output = _run_lume_gate(root, info, "feat(lume): branch")
    assert code == 1


@pytest.mark.parametrize("raw_content", ["{broken json", "null", "{}"])
def test_red_gate_rejects_corrupt_manifest_json(tmp_path: Path, raw_content: str) -> None:
    root = tmp_path / "bad_json"
    info = _setup_lume_red_repo(root)
    head = _add_lume_green(root)
    manifest_path = tmp_path / "corrupt.json"
    manifest_path.write_text(raw_content, encoding="utf-8")
    code, _output = _capture_gate(root, (info["base"], head), "feat(lume): bad json", manifest_path)
    assert code == 1


# --------------------------------------------------------------------------- pr_spec_gate.py


def test_spec_gate_lume_without_and_with_spec() -> None:
    lines: list[str] = []
    assert pr_spec_gate.check_files(
        ("lume/geometry/roof.py",), "feat(lume): новый модуль", "Closes #1", lines.append
    ) == 1
    assert pr_spec_gate.check_files(
        ("lume/geometry/roof.py", "openspec/specs/lume-geometry/spec.md"),
        "feat(lume): новый модуль", "Closes #1", lines.append,
    ) == 0
    assert pr_spec_gate.check_files(
        ("lume/geometry/roof.py",), "feat(lume): новый модуль",
        "Спека не затронута: внутренний рефакторинг без смены контракта", lines.append,
    ) == 0


def test_spec_gate_changed_files_includes_deletions(tmp_path: Path) -> None:
    root = tmp_path / "spec_del"
    _init_git(root)
    _write(root, "lume/old.py", "a = 1\n")
    _write(root, "genfacade/old.py", "b = 2\n")
    base = _commit(root, "base")
    pr_red_gate.git(root, "rm", "lume/old.py", "genfacade/old.py")
    head = _commit(root, "feat(lume): drop old")
    files = pr_spec_gate.changed_files(root, base, head)
    assert "lume/old.py" in files
    assert "genfacade/old.py" in files
    assert pr_spec_gate.check_files(files, "feat(lume): убрать старый модуль", "Closes #2") == 1


# --------------------------------------------------------------------------- source_check.py


def test_source_check_existing_selftest_remains_green() -> None:
    assert source_check.selftest() == 0


@pytest.mark.parametrize("ref", [PHYSICS_ANCHOR, NORM_ANCHOR, STYLES_ROW, MODE2_ROW, PHYS_PTR])
def test_source_check_accepts_valid_research_refs(tmp_path: Path, ref: str) -> None:
    root = _setup_research_project(tmp_path / "valid_ref", extra_source=ref)
    assert source_check.run(root) == []


def test_source_check_accepts_hypothesis_with_decision(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "hyp_ok")
    spec_path = root / SPEC_REL
    updated = spec_path.read_text(encoding="utf-8").replace(
        "PRD 2.2 (стр. 5–6)", f"PRD 2.2 (стр. 5–6); {HYP_ANCHOR}"
    )
    spec_path.write_text(updated, encoding="utf-8")
    assert source_check.run(root) == []


def _assert_research_problem(root: Path, msg: str = "") -> list[str]:
    problems = source_check.run(root)
    assert problems, msg or "ожидалось нарушение сверки docs/research/"
    assert all("не по форме" not in item for item in problems), f"ложный отказ формы: {problems}"
    return problems


def test_source_check_rejects_unregistered_research_doc(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "unreg", extra_source="docs/research/nope.md#src-x")
    _assert_research_problem(root)


def test_source_check_rejects_file_sha_mismatch(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "file_sha", extra_source=PHYSICS_ANCHOR)
    phys = root / RESEARCH_REL / "physics.md"
    phys.write_text(phys.read_text(encoding="utf-8") + "\nизменено\n", encoding="utf-8")
    _assert_research_problem(root)


def test_source_check_rejects_missing_md_anchor(tmp_path: Path) -> None:
    bad_ref = "docs/research/physics.md#src-no-such-anchor"
    root = _setup_research_project(tmp_path / "bad_anchor", extra_source=bad_ref)
    _assert_research_problem(root)


def test_source_check_rejects_stale_section_sha(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "sec_sha", extra_source=PHYSICS_ANCHOR)
    phys = root / RESEARCH_REL / "physics.md"
    updated = phys.read_text(encoding="utf-8").replace(
        "Без прямого солнца", "С прямым солнцем", 1
    )
    _rehash_doc(root, "physics.md", updated.encode("utf-8"), rescan_sections=False)
    _assert_research_problem(root)


def test_source_check_rejects_hypothesis_without_decision(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "hyp_bad", extra_source=HYP_ANCHOR)
    _assert_research_problem(root, "ссылка на секцию hypothesis без решения агента")


def test_source_check_rejects_unverified_marker_in_section(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "unverified", extra_source=PHYSICS_ANCHOR)
    phys = root / RESEARCH_REL / "physics.md"
    marker = "[" + "не проверено]"
    updated = phys.read_text(encoding="utf-8").replace(
        "Без прямого солнца", f"Без прямого солнца ({marker})", 1
    )
    _rehash_doc(root, "physics.md", updated.encode("utf-8"), rescan_sections=True)
    _assert_research_problem(root)


@pytest.mark.parametrize(
    "bad_ref",
    [
        "docs/research/styles-24x183.tsv#999",
        "docs/research/mode2-openings.tsv#st-missing-0-1",
        "docs/research/gf862-physics-summary.json#/missing",
    ],
)
def test_source_check_rejects_missing_row_and_pointer(tmp_path: Path, bad_ref: str) -> None:
    root = _setup_research_project(tmp_path / "bad_frag", extra_source=bad_ref)
    _assert_research_problem(root)


def test_source_check_rejects_tsv_row_absent_on_disk(tmp_path: Path) -> None:
    bad_ref = "docs/research/styles-24x183.tsv#999"
    root = _setup_research_project(tmp_path / "ghost_row", extra_source=bad_ref)
    data = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))
    doc = next(item for item in data["documents"] if Path(item["path"]).name == "styles-24x183.tsv")
    doc["sections"]["row_ids"].append("999")
    _save_research_manifest(root, data)
    _assert_research_problem(root)


def test_source_check_accepts_research_ref_in_entity_table(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "entity_ok")
    spec_path = root / SPEC_REL
    updated = spec_path.read_text(encoding="utf-8").replace(
        "Ответы продукта №2 (стр. 5–6)", f"Ответы продукта №2 (стр. 5–6); {STYLES_ROW}"
    )
    spec_path.write_text(updated, encoding="utf-8")
    assert source_check.run(root) == []


# --------------------------------------------------------------------------- EXTERNAL_PINNED


@pytest.mark.parametrize(
    ("donor_name", "target_type"),
    [
        ("twister.md", research_manifest.DocType.EXTERNAL_PAPER),
        ("sp-7-13130-2013.md", research_manifest.DocType.EXTERNAL_NORM),
    ],
)
def test_research_manifest_rejects_external_outside_pinned(
    tmp_path: Path, donor_name: str, target_type: research_manifest.DocType
) -> None:
    root = tmp_path / "ext_spoof"
    shutil.copytree(ROOT / RESEARCH_REL, root / RESEARCH_REL)
    data = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))
    by_name = {Path(item["path"]).name: item for item in data["documents"]}
    target = by_name["physics.md"]
    target["doc_type"] = target_type.value
    target["external"] = dict(by_name[donor_name]["external"])
    target["origin_commit"] = None
    target["origin_sha256"] = None
    target["source_path"] = None
    _save_research_manifest(root, data)
    assert research_manifest.main(["--check", "--root", str(root)]) == 1
    assert research_manifest.main(["--build", "--root", str(root)]) == 1

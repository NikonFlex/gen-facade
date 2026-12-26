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
TSV_HYP = "docs/research/style-wave.tsv#1"
STYLES_ROW = "docs/research/styles-24x183.tsv#1"
MODE2_ROW = "docs/research/mode2-openings.tsv#st-100804-1-1"
PHYS_PTR = "docs/research/gf862-physics-summary.json#/counts"
EXTRA_REQ = "\n### Requirement: {title}\nСистема MUST.\n\n**Источник:** {source}\n"
LUME_TEST_BODY = (
    "def test_double():\n    from lume.foo import double\n    assert double(3) == 6\n"
)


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


def _build_manifest_dict(root: Path, base: str, red: str, target: str) -> dict[str, Any]:
    test_rel = target.split("::", 1)[0]
    manifest: dict[str, Any] = {
        "base_sha": base,
        "red_commit_sha": red,
        "red_tree": pr_red_gate.git(root, "rev-parse", f"{red}^{{tree}}").strip(),
        "nodeids": [target],
        "test_sha256": {test_rel: _sha256_file(root / test_rel)},
        "pytest_config_hash": _sha256_file(root / "pyproject.toml"),
        "expected_failure_markers": {target: "ModuleNotFoundError: No module named 'lume'"},
    }
    conftest = root / "tests/conftest.py"
    if conftest.is_file():
        manifest["conftest_hashes"] = {"tests/conftest.py": _sha256_file(conftest)}
    fixture = root / "tests/data.json"
    if fixture.is_file():
        manifest["fixture_hashes"] = {"tests/data.json": _sha256_file(fixture)}
    return manifest


def _setup_lume_red_repo(root: Path, test_body: str | None = None) -> dict[str, Any]:
    _init_git(root)
    _write(root, "pyproject.toml", '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    _write(root, "tests/conftest.py", "# базовый conftest\n")
    _write(root, "tests/data.json", '{"v": 1}\n')
    _write(root, "genfacade/__init__.py", "")
    base = _commit(root, "base")
    test_rel = "tests/unit/test_foo.py"
    _write(root, test_rel, test_body or LUME_TEST_BODY)
    red = _commit(root, "test: red lume")
    manifest = _build_manifest_dict(root, base, red, f"{test_rel}::test_double")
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


def _setup_research_project(
    root: Path, extra_source: str | None = None, req_title: str = "Проверка"
) -> Path:
    source_check.make_project(root)
    shutil.copytree(ROOT / RESEARCH_REL, root / RESEARCH_REL)
    if extra_source is not None:
        spec_path = root / SPEC_REL
        extra = EXTRA_REQ.format(title=req_title, source=extra_source)
        spec_path.write_text(spec_path.read_text(encoding="utf-8") + extra, encoding="utf-8")
        map_path = root / SOURCE_MAP_REL
        map_text = map_path.read_text(encoding="utf-8").replace("| — | 3 |", "| — | 4 |", 1)
        map_path.write_text(map_text, encoding="utf-8")
    return root


def _save_research_manifest(root: Path, data: dict[str, Any]) -> None:
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
    (root / MANIFEST_REL).write_bytes(f"{raw}\n".encode())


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


def _spoof_physics_external(
    root: Path, donor_name: str, target_type: research_manifest.DocType
) -> None:
    data = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))
    by_name = {Path(item["path"]).name: item for item in data["documents"]}
    target = by_name["physics.md"]
    target["doc_type"] = target_type.value
    target["external"] = dict(by_name[donor_name]["external"])
    target["origin_commit"] = None
    target["origin_sha256"] = None
    target["source_path"] = None
    _save_research_manifest(root, data)


def _init_calc_base(root: Path, extra_base: dict[str, str] | None = None) -> str:
    _init_git(root)
    files = {
        "pyproject.toml": '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n',
        "genfacade/__init__.py": "",
        "genfacade/calc.py": "def value():\n    return 1\n",
        **(extra_base or {}),
    }
    for rel, text in files.items():
        _write(root, rel, text)
    return _commit(root, "base")


def _setup_genfacade_red_green(root: Path) -> dict[str, Any]:
    base = _init_calc_base(root)
    test_rel = "tests/unit/test_calc.py"
    body = "from genfacade.calc import value\n\n\ndef test_val():\n    assert value() == 2\n"
    _write(root, test_rel, body)
    red = _commit(root, "test: red calc")
    _write(root, "genfacade/calc.py", "def value():\n    return 2\n")
    head = _commit(root, "feat: calc")
    manifest = _build_manifest_dict(root, base, red, f"{test_rel}::test_val")
    manifest["expected_failure_markers"] = {f"{test_rel}::test_val": "AssertionError"}
    return {"base": base, "red": red, "head": head, "manifest": manifest}


def _setup_two_target_repo(
    root: Path, body: str, extra_base: dict[str, str] | None = None
) -> dict[str, Any]:
    base = _init_calc_base(root, extra_base)
    test_rel = "tests/unit/test_two.py"
    _write(root, test_rel, body)
    red = _commit(root, "test: red two targets")
    nodeids = [f"{test_rel}::test_target", f"{test_rel}::test_other"]
    manifest = _build_manifest_dict(root, base, red, nodeids[0])
    manifest["nodeids"] = nodeids
    manifest["expected_failure_markers"] = {nid: "AssertionError" for nid in nodeids}
    if (root / "conftest.py").is_file():
        manifest["conftest_hashes"] = {"conftest.py": _sha256_file(root / "conftest.py")}
    return {"base": base, "red": red, "test_rel": test_rel, "manifest": manifest}


def _finish_calc_green(
    root: Path, info: dict[str, Any], extra_head: dict[str, str] | None = None
) -> tuple[int, str]:
    _write(root, "genfacade/calc.py", "def value():\n    return 2\n")
    for rel, text in (extra_head or {}).items():
        _write(root, rel, text)
    head = _commit(root, "feat: calc green")
    manifest_path = _write_manifest(root, info["manifest"])
    return _capture_gate(root, (info["base"], head), "feat: two targets", manifest_path)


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


def test_gates_detect_move_out_of_lume(tmp_path: Path) -> None:
    root = tmp_path / "move_out"
    _init_git(root)
    _write(root, "lume/old.py", "x = 1\n")
    base = _commit(root, "base")
    pr_red_gate.git(root, "mv", "lume/old.py", "old.py")
    head = _commit(root, "feat: move out")
    found = pr_red_gate.changes(root, base, head)
    assert "lume/old.py" in found.files
    assert found.code is True
    spec_files = pr_spec_gate.changed_files(root, base, head)
    assert pr_spec_gate.check_files(spec_files, "feat: move out", "Closes #1") == 1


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


def test_red_gate_rejects_module_import_error_with_manifest(tmp_path: Path) -> None:
    root = tmp_path / "mod_import_manifest"
    body = "from lume.foo import double\n\n\ndef test_double():\n    assert double(3) == 6\n"
    info = _setup_lume_red_repo(root, test_body=body)
    code, output = _run_lume_gate(root, info, "feat(lume): exit 2 forbidden")
    assert code == 1
    assert "pytest на базе завершился с кодом" in output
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
    edited = "def test_double():\n    from lume.foo import double\n    assert True\n"
    _write(root, info["test_rel"], edited)
    code, _output = _run_lume_gate(root, info, "feat(lume): правка теста")
    assert code == 1


@pytest.mark.parametrize("action", ["delete", "rename"])
def test_red_gate_rejects_deleted_or_renamed_test_after_red(tmp_path: Path, action: str) -> None:
    root = tmp_path / f"drop_test_{action}"
    info = _setup_lume_red_repo(root)
    if action == "delete":
        pr_red_gate.git(root, "rm", info["test_rel"])
    else:
        pr_red_gate.git(root, "mv", info["test_rel"], "tests/unit/hidden.py")
    code, _output = _run_lume_gate(root, info, "feat(lume): убрать тест")
    assert code == 1


def test_red_gate_rejects_conftest_edit_after_red(tmp_path: Path) -> None:
    root = tmp_path / "tamper_conftest"
    info = _setup_lume_red_repo(root)
    _write(root, "tests/conftest.py", "# изменённый conftest\n")
    code, _output = _run_lume_gate(root, info, "feat(lume): conftest")
    assert code == 1


def test_red_gate_rejects_added_root_conftest_after_red(tmp_path: Path) -> None:
    root = tmp_path / "root_conftest"
    info = _setup_lume_red_repo(root)
    _write(root, "conftest.py", "def pytest_collection_modifyitems(items):\n    items.clear()\n")
    code, _output = _run_lume_gate(root, info, "feat(lume): root conftest")
    assert code == 1


@pytest.mark.parametrize(
    "ini_text",
    [
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\naddopts = "-q"\n',
        '[tool.pytest.ini_options]\ntestpaths  = ["tests"]\n',
    ],
)
def test_red_gate_rejects_pytest_ini_edit_after_red(tmp_path: Path, ini_text: str) -> None:
    root = tmp_path / "tamper_ini"
    info = _setup_lume_red_repo(root)
    _write(root, "pyproject.toml", ini_text)
    code, _output = _run_lume_gate(root, info, "feat(lume): ini")
    assert code == 1


@pytest.mark.parametrize("marker", ["@pytest.mark.skip(reason='off')", "@pytest.mark.xfail"])
def test_red_gate_rejects_skip_and_xfail_markers(tmp_path: Path, marker: str) -> None:
    root = tmp_path / "marker_case"
    body = f"import pytest\n\n\n{marker}\n{LUME_TEST_BODY}"
    info = _setup_lume_red_repo(root, test_body=body)
    code, _output = _run_lume_gate(root, info, "feat(lume): marker")
    assert code == 1


@pytest.mark.parametrize(
    ("body", "target_suffix"),
    [
        (
            "from pytest import mark\n\n@mark.skipif(True, reason='off')\n"
            f"{LUME_TEST_BODY}\ndef test_real_fail():\n    assert False\n",
            "test_double",
        ),
        (
            "import pytest\n\n@pytest.mark.parametrize('v', "
            "[pytest.param(1, marks=pytest.mark.xfail)])\n"
            "def test_double(v):\n    assert v == 1\n\ndef test_real_fail():\n    assert False\n",
            "test_double[1]",
        ),
        (
            "import pytest\n\npytestmark = pytest.mark.skip\n"
            f"{LUME_TEST_BODY}\ndef test_real_fail():\n    assert False\n",
            "test_double",
        ),
    ],
)
def test_red_gate_rejects_tricky_skip_xfail_markers(
    tmp_path: Path, body: str, target_suffix: str
) -> None:
    root = tmp_path / "tricky_marker"
    info = _setup_lume_red_repo(root, test_body=body)
    rel = info["test_rel"]
    info["manifest"]["nodeids"] = [f"{rel}::{target_suffix}", f"{rel}::test_real_fail"]
    info["manifest"]["expected_failure_markers"] = {
        f"{rel}::{target_suffix}": "skipped",
        f"{rel}::test_real_fail": "AssertionError",
    }
    code, output = _run_lume_gate(root, info, "feat(lume): tricky marker")
    assert code == 1
    assert "RedManifest" in output, f"ожидался отказ RedManifest, получено: {output!r}"


@pytest.mark.parametrize(
    "ghost_nodeid",
    [
        "tests/unit/test_ghost.py::test_ghost",
        "tests/unit/test_foo.py::TestGhost::test_double[absent]",
    ],
)
def test_red_gate_rejects_ghost_nodeids(tmp_path: Path, ghost_nodeid: str) -> None:
    root = tmp_path / "ghost_nodeid"
    info = _setup_lume_red_repo(root)
    info["manifest"]["nodeids"] = [ghost_nodeid]
    code, _output = _run_lume_gate(root, info, "feat(lume): ghost nodeid")
    assert code == 1


def test_red_gate_rejects_non_ancestor_red_commit(tmp_path: Path) -> None:
    root = tmp_path / "non_ancestor"
    info = _setup_lume_red_repo(root)
    pr_red_gate.git(root, "checkout", "-b", "other", info["base"])
    _write(root, info["test_rel"], LUME_TEST_BODY)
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


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("nodeids", [None]),
        ("fixture_hashes", True),
        ("conftest_hashes", []),
        ("expected_failure_markers", False),
        ("red_tree", "0" * 40),
        ("pytest_config_hash", "0" * 64),
    ],
)
def test_red_gate_rejects_invalid_manifest_fields(
    tmp_path: Path, field: str, value: Any
) -> None:
    root = tmp_path / f"bad_field_{field}"
    info = _setup_lume_red_repo(root)
    info["manifest"][field] = value
    code, _output = _run_lume_gate(root, info, f"feat(lume): bad {field}")
    assert code == 1


TWO_OK_BODY = (
    "from genfacade.calc import value\n\n\n"
    "def test_target():\n    assert value() == 2\n\n\n"
    "def test_other():\n    assert value() == 2\n"
)


def test_red_gate_rejects_toml_comment_header_edit(tmp_path: Path) -> None:
    root = tmp_path / "toml_comment"
    ini_base = '[tool.pytest.ini_options] # tests\ntestpaths = ["tests"]\n'
    info = _setup_two_target_repo(root, TWO_OK_BODY, {"pyproject.toml": ini_base})
    ini_head = ini_base + 'addopts = "-k other"\n'
    code, _output = _finish_calc_green(root, info, {"pyproject.toml": ini_head})
    assert code == 1


@pytest.mark.parametrize("call_expr", ['pytest.skip("off")', 'pytest.xfail("off")'])
def test_red_gate_rejects_runtime_skip_and_xfail(tmp_path: Path, call_expr: str) -> None:
    body = (
        "import pytest\nfrom genfacade.calc import value\n\n\n"
        f"def test_target():\n    {call_expr}\n\n\n"
        "def test_other():\n    assert value() == 2\n"
    )
    root = tmp_path / "runtime_skip"
    info = _setup_two_target_repo(root, body)
    code, _output = _finish_calc_green(root, info)
    assert code == 1


def test_red_gate_rejects_trylast_conftest_skip(tmp_path: Path) -> None:
    hook = (
        "import pytest\n\n\n"
        "@pytest.hookimpl(trylast=True)\n"
        "def pytest_collection_modifyitems(items):\n"
        '    items[0].add_marker(pytest.mark.skip(reason="late"))\n'
    )
    root = tmp_path / "trylast_hook"
    info = _setup_two_target_repo(root, TWO_OK_BODY, {"conftest.py": hook})
    code, _output = _finish_calc_green(root, info)
    assert code == 1


def test_red_gate_rejects_added_pytest_ini_deselect(tmp_path: Path) -> None:
    root = tmp_path / "added_pytest_ini"
    info = _setup_two_target_repo(root, TWO_OK_BODY)
    code, _output = _finish_calc_green(root, info, {"pytest.ini": "[pytest]\naddopts = -k other\n"})
    assert code == 1


def test_red_gate_rejects_conflicting_hash_categories(tmp_path: Path) -> None:
    root = tmp_path / "hash_conflict"
    info = _setup_two_target_repo(root, TWO_OK_BODY)
    rel = info["test_rel"]
    real_sha = info["manifest"]["test_sha256"][rel]
    info["manifest"]["test_sha256"][rel] = "0" * 64
    info["manifest"]["fixture_hashes"] = {rel: real_sha}
    code, _output = _finish_calc_green(root, info)
    assert code == 1


@pytest.mark.parametrize("bad_digest", ["", "not-a-sha"])
def test_red_gate_rejects_invalid_missing_fixture_hash(tmp_path: Path, bad_digest: str) -> None:
    root = tmp_path / "empty_fixture_hash"
    info = _setup_two_target_repo(root, TWO_OK_BODY)
    info["manifest"]["fixture_hashes"] = {"tests/never.json": bad_digest}
    code, _output = _finish_calc_green(root, info)
    assert code == 1


MULTILINE_INI = (
    '[tool.pytest.ini_options]\n'
    'testpaths = """\n[tu]ests\n"""\n'
    'filterwarnings = [\n  "ignore::UserWarning",\n]\n'
    'addopts = "-q"\n'
)


def _setup_fixture_red_repo(root: Path, test_body: str, use_json: bool = False) -> dict[str, Any]:
    base = _init_calc_base(root)
    if use_json:
        _write(root, "tests/fix.json", '{"target": 2}\n')
        conftest = (
            "import json\nfrom pathlib import Path\nimport pytest\n\n\n"
            "@pytest.fixture\ndef sample():\n"
            '    return json.loads(Path(__file__).with_name("fix.json").read_text())["target"]\n'
        )
    else:
        conftest = "import pytest\n\n\n@pytest.fixture\ndef sample():\n    return 2\n"
    _write(root, "tests/conftest.py", conftest)
    test_rel = "tests/test_val.py"
    _write(root, test_rel, test_body)
    red = _commit(root, "test: red with new fixture")
    manifest = _build_manifest_dict(root, base, red, f"{test_rel}::test_target")
    manifest["expected_failure_markers"] = {f"{test_rel}::test_target": "AssertionError"}
    if use_json:
        manifest["fixture_hashes"] = {"tests/fix.json": _sha256_file(root / "tests/fix.json")}
    return {"base": base, "red": red, "test_rel": test_rel, "manifest": manifest}


def test_red_gate_rejects_fixture_setup_error_masquerading_as_red(tmp_path: Path) -> None:
    root = tmp_path / "fixture_setup_err"
    body = (
        "from genfacade.calc import value\n\n\n"
        "def test_target(sample):\n    assert sample == 2 and value() > 0\n"
    )
    info = _setup_fixture_red_repo(root, body, use_json=False)
    code, _output = _finish_calc_green(root, info)
    assert code == 1


def test_red_gate_accepts_new_conftest_and_fixture_in_red(tmp_path: Path) -> None:
    root = tmp_path / "fixture_valid_red"
    body = (
        "from genfacade.calc import value\n\n\n"
        "def test_target(sample):\n    assert value() == sample\n"
    )
    info = _setup_fixture_red_repo(root, body, use_json=True)
    code, output = _finish_calc_green(root, info)
    assert code == 0, output


def test_red_gate_rejects_pytest_ini_edit_after_multiline_brackets(tmp_path: Path) -> None:
    root = tmp_path / "multiline_ini_edit"
    info = _setup_two_target_repo(root, TWO_OK_BODY, {"pyproject.toml": MULTILINE_INI})
    head_ini = MULTILINE_INI.replace('addopts = "-q"', 'addopts = "-v"')
    code, _output = _finish_calc_green(root, info, {"pyproject.toml": head_ini})
    assert code == 1


def test_red_gate_allows_other_section_after_multiline_ini(tmp_path: Path) -> None:
    root = tmp_path / "multiline_ini_other"
    info = _setup_two_target_repo(root, TWO_OK_BODY, {"pyproject.toml": MULTILINE_INI})
    info["manifest"].pop("pytest_config_hash", None)
    head_ini = MULTILINE_INI + "\n[tool.other]\nflag = true\n"
    code, output = _finish_calc_green(root, info, {"pyproject.toml": head_ini})
    assert code == 0, output


def test_red_gate_rejects_early_stop_hiding_second_target(tmp_path: Path) -> None:
    root = tmp_path / "early_stop_x"
    body = (
        "import pytest\nfrom genfacade.calc import value\n\n\n"
        "def test_target():\n    assert value() == 2\n\n\n"
        "def test_other():\n    if value() == 1:\n"
        '        pytest.skip("off")\n    assert value() == 2\n'
    )
    ini = '[tool.pytest.ini_options]\ntestpaths = ["tests"]\naddopts = "-x"\n'
    info = _setup_two_target_repo(root, body, {"pyproject.toml": ini})
    code, _output = _finish_calc_green(root, info)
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


@pytest.mark.parametrize("hyp_ref", [HYP_ANCHOR, TSV_HYP])
def test_source_check_accepts_hypothesis_with_decision(tmp_path: Path, hyp_ref: str) -> None:
    root = _setup_research_project(tmp_path / "hyp_ok")
    spec_path = root / SPEC_REL
    updated = spec_path.read_text(encoding="utf-8").replace(
        "PRD 2.2 (стр. 5–6)", f"PRD 2.2 (стр. 5–6); {hyp_ref}"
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


@pytest.mark.parametrize("hyp_source", [HYP_ANCHOR, TSV_HYP, f"{TSV_HYP}; {HYP_ANCHOR}"])
def test_source_check_rejects_hypothesis_without_decision(tmp_path: Path, hyp_source: str) -> None:
    root = _setup_research_project(tmp_path / "hyp_bad", extra_source=hyp_source)
    _assert_research_problem(root, f"гипотеза без решения должна отклоняться: {hyp_source}")


def test_source_check_isolates_hypothesis_from_entity_same_name(tmp_path: Path) -> None:
    root = _setup_research_project(
        tmp_path / "same_name", extra_source=HYP_ANCHOR, req_title="срок"
    )
    _assert_research_problem(root, "источник поля таблицы не должен снимать отказ с требования")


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


def test_source_check_handles_manifest_only_json_pointer(tmp_path: Path) -> None:
    bad_ref = "docs/research/gf862-physics-summary.json#/missing"
    root = _setup_research_project(tmp_path / "ghost_ptr", extra_source=bad_ref)
    data = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))
    target_name = "gf862-physics-summary.json"
    doc = next(item for item in data["documents"] if Path(item["path"]).name == target_name)
    doc["sections"]["pointers"].append("/missing")
    _save_research_manifest(root, data)
    _assert_research_problem(root)


def test_source_check_rejects_external_role_spoof(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "ext_role", extra_source=PHYSICS_ANCHOR)
    _spoof_physics_external(root, "twister.md", research_manifest.DocType.EXTERNAL_PAPER)
    _assert_research_problem(root, "source_check должен отклонять подмену роли external")


def test_source_check_distinct_error_messages_c27(tmp_path: Path) -> None:
    unreg = _setup_research_project(tmp_path / "unreg", extra_source="docs/research/nope.md#src-x")
    missing_file = _setup_research_project(tmp_path / "missing_file", extra_source=PHYSICS_ANCHOR)
    (missing_file / RESEARCH_REL / "physics.md").unlink()
    unreg_msg = " ".join(_assert_research_problem(unreg))
    miss_msg = " ".join(_assert_research_problem(missing_file))
    assert "не зарегистрирован" in unreg_msg and "не зарегистрирован" not in miss_msg
    bad_anchor_ref = "docs/research/physics.md#src-no-such-anchor"
    no_anchor = _setup_research_project(tmp_path / "no_anchor", extra_source=bad_anchor_ref)
    stale_sha = _setup_research_project(tmp_path / "stale_sha", extra_source=PHYSICS_ANCHOR)
    phys = stale_sha / RESEARCH_REL / "physics.md"
    edited = phys.read_text(encoding="utf-8").replace("Без прямого солнца", "С прямым солнцем", 1)
    _rehash_doc(stale_sha, "physics.md", edited.encode("utf-8"), rescan_sections=False)
    no_anchor_msg = " ".join(_assert_research_problem(no_anchor))
    stale_msg = " ".join(_assert_research_problem(stale_sha))
    assert "отсутствует или изменён" not in no_anchor_msg
    assert "отсутствует или изменён" not in stale_msg


def test_source_check_handles_partial_manifest_corruption(tmp_path: Path) -> None:
    root = _setup_research_project(tmp_path / "partial_corrupt", extra_source=PHYSICS_ANCHOR)
    data = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))
    target = next(item for item in data["documents"] if Path(item["path"]).name == "physics.md")
    target["doc_type"] = research_manifest.DocType.EXTERNAL_PAPER.value
    _save_research_manifest(root, data)
    _assert_research_problem(root, "частичная порча manifest.json должна давать диагностику")


def test_source_check_distinct_anchor_messages_c27(tmp_path: Path) -> None:
    missing_ref = "docs/research/physics.md#src-no-such-anchor"
    r_manifest = _setup_research_project(tmp_path / "c27_manifest", extra_source=missing_ref)
    disk_ref = "docs/research/physics.md#src-absent"
    r_disk = _setup_research_project(tmp_path / "c27_disk", extra_source=disk_ref)
    data = json.loads((r_disk / MANIFEST_REL).read_text(encoding="utf-8"))
    doc = next(item for item in data["documents"] if Path(item["path"]).name == "physics.md")
    doc["sections"].append({
        "anchor": "#src-absent",
        "evidence_class": research_manifest.EvidenceClass.PROVEN_FACT.value,
        "heading": "Absent",
        "level": 2,
        "sha256": "0" * 64,
    })
    _save_research_manifest(r_disk, data)
    r_stale = _setup_research_project(tmp_path / "c27_stale", extra_source=PHYSICS_ANCHOR)
    phys = r_stale / RESEARCH_REL / "physics.md"
    edited = phys.read_text(encoding="utf-8").replace("Без прямого солнца", "С прямым солнцем", 1)
    _rehash_doc(r_stale, "physics.md", edited.encode("utf-8"), rescan_sections=False)
    anchors = ("#src-no-such-anchor", "#src-absent", "#src-границы-доказательства")
    reasons = [
        next(p for p in _assert_research_problem(proj) if anchor in p)
        .split(" — ", 1)[-1].replace(anchor, "<A>")
        for proj, anchor in zip((r_manifest, r_disk, r_stale), anchors, strict=True)
    ]
    assert len(set(reasons)) == 3, f"три причины должны различаться: {reasons}"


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
    _spoof_physics_external(root, donor_name, target_type)
    assert research_manifest.main(["--check", "--root", str(root)]) == 1
    assert research_manifest.main(["--build", "--root", str(root)]) == 1

"""Красные тесты консервации и проверки архива v1.0-legacy-gpt (gf#864).

Публичный контракт модуля ``tools.archive_v1_legacy`` (стандартная библиотека Python):

Константы:
    SCRIPT_DIR: Path
    BASE_COMMIT = "4c930ba636c64595d09418e3643daa7db1e3c654"
    BASE_TREE = "71fa38903f2ba2ede9352638bc35209f40c01b36"
    ARCHIVE_NAME = "v1.0-legacy-gpt"
    MANIFEST_FILENAME = "v1_legacy_manifest.json"
    MANIFEST_SHA256 = "bf887fc8b6aa999376401eb29a4061c98a930daf18b13550e88c833e8c7832ce"
    VAL_SHA256 = "44aee6103bdb6192812b82c8127ddc0f3fc46e30802b97192c1b91f34d4a0d79"
    VAL_DIRNAME = "v1_legacy_val"
    EXPECTED_CASE_IDS = ("rect-000040", "rect-000058")
    TRANSITIONS: dict[State, frozenset[State]]

StrEnum:
    State: INIT="init", CHECKING="checking", INSTALLING="installing", RUNNING="running",
        VERIFIED="verified", FAILED="failed", TIMED_OUT="timed_out"
    Reason: ARCHIVE_MANIFEST_INVALID, ARCHIVE_SOURCE_INVALID, ARCHIVE_WHEEL_INVALID,
        ARCHIVE_RELEASE_INVALID, ARCHIVE_VAL_INVALID, ARCHIVE_ISOLATION_INVALID,
        ARCHIVE_RUN_FAILED, ARCHIVE_TIMEOUT, ARCHIVE_IO_ERROR (значения в lower_snake с archive_)
    Step1Kind: STUB="stub"
    DeviceKind: CPU="cpu"
    RunMode: WITH_OPENINGS="with_openings"
    ValSplit: VAL="val"
    ValSource: SYNTHETIC="synthetic"

Исключение и записи:
    ArchiveError(reason: Reason, detail: str = "")
    Case(id, seed, path, sha256, text, mode)
    Manifest(archive, commit_sha, tree_sha, source_paths, source_sha256, source_epoch,
        wheel, wheel_sha256, dependencies, resources_sha256, release_assets, adapter_files,
        step1, step4, device, layout_seed, threads, timeout_s, cases, val_sha256,
        expected, run_argv, reproduce)
    PackPaths(repo, release_dir, wheelhouse, bundle)
    VerifyPaths(bundle, out, manifest_sha256)
    CaseResult(id, argv, exit_code, elapsed_s, step1_model, layout_model, attempts, outputs, reason)
    Report(path, data, state=State.INIT, reason=None)

Функции:
    sha256(path: Path) -> str
    read_manifest(path: Path, expected: str) -> Manifest
    validate_manifest(raw: dict[str, object]) -> Manifest
    check_source_tar(tar_path: Path, manifest: Manifest) -> None
    check_wheels(wheelhouse: Path, source_tar: Path, manifest: Manifest) -> dict[str, str]
    check_release(folder: Path, manifest: Manifest) -> dict[str, str]
    restore_models(release_dir: Path, work: Path, manifest: Manifest) -> dict[str, str]
    check_val(folder: Path, manifest: Manifest) -> dict[str, str]
    check_platform() -> dict[str, str]
    clean_env(venv: Path, home: Path, manifest: Manifest) -> dict[str, str]
    install(bundle: Path, work: Path, manifest: Manifest) -> tuple[Path, dict[str, object]]
    run_case(venv: Path, work: Path, case: Case, manifest: Manifest) -> CaseResult
    pack(paths: PackPaths) -> None
    transition(report: Report, target: State, reason: Reason | None = None) -> None
    verify_clean_venv(paths: VerifyPaths) -> int
    selftest() -> int
    main(argv: list[str] | None = None) -> int
"""

from __future__ import annotations

import copy
import hashlib
import importlib
import io
import json
import os
import platform
import runpy
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULE_NAME = "tools.archive_v1_legacy"
BASE_COMMIT = "4c930ba636c64595d09418e3643daa7db1e3c654"
BASE_TREE = "71fa38903f2ba2ede9352638bc35209f40c01b36"
ARCHIVE_NAME = "v1.0-legacy-gpt"
MANIFEST_SHA256 = "bf887fc8b6aa999376401eb29a4061c98a930daf18b13550e88c833e8c7832ce"
VAL_SHA256 = "44aee6103bdb6192812b82c8127ddc0f3fc46e30802b97192c1b91f34d4a0d79"
WHEEL_NAME = "genfacade-0.0.1-py3-none-any.whl"
DEP_WHEEL = "numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
ADAPTER_PREFIX = "data/models/step1-lora-v3/"
ADAPTER_NAMES = (
    "README.md",
    "adapter_config.json",
    "adapter_model.safetensors",
    "chat_template.jinja",
    "loss.json",
    "summary.md",
    "tokenizer.json",
    "tokenizer_config.json",
)
RESOURCE_FILES = {
    "genfacade/config": "genfacade/config/default.toml",
    "genfacade/viewer/static": "genfacade/viewer/static/index.html",
    "genfacade/models/stub_data": "genfacade/models/stub_data/rules.json",
    "braille": "braille/agent.js",
}
RELEASE_BINARIES = ("layout-model.pt", "layout-model.json", "step1-lora-v3.tar.gz")
EXPECTED_STATES = frozenset(
    {"init", "checking", "installing", "running", "verified", "failed", "timed_out"}
)
EXPECTED_REASONS = frozenset(
    {
        "archive_manifest_invalid",
        "archive_source_invalid",
        "archive_wheel_invalid",
        "archive_release_invalid",
        "archive_val_invalid",
        "archive_isolation_invalid",
        "archive_run_failed",
        "archive_timeout",
        "archive_io_error",
    }
)
EXPECTED_TRANSITIONS = {
    "init": frozenset({"checking", "failed", "timed_out"}),
    "checking": frozenset({"installing", "failed", "timed_out"}),
    "installing": frozenset({"running", "failed", "timed_out"}),
    "running": frozenset({"verified", "failed", "timed_out"}),
    "verified": frozenset(),
    "failed": frozenset(),
    "timed_out": frozenset(),
}
SVG_PAYLOADS = {
    "rect-000040": b"<svg id='r40'/>\n",
    "rect-000058": b"<svg id='r58'/>\n",
}
OUT_SVG = b"<svg>sheet</svg>\n"
OUT_JSON = b'{"facades":[{"id":"north"}]}\n'
PY_SOURCE = b"VALUE = 1\n"
CASE_TEXT = "Одноэтажный дом в современном стиле с плоской крышей"


def _load_module() -> ModuleType:
    try:
        return importlib.import_module(MODULE_NAME)
    except ModuleNotFoundError as exc:
        if exc.name == MODULE_NAME:
            pytest.fail("gf864: archive_v1_legacy contract missing")
        raise


def _hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canon_val_sha(cases: list[dict[str, object]]) -> str:
    raw = json.dumps(cases, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _hex(raw.encode("utf-8"))


def _resource_hash(entries: dict[str, bytes]) -> str:
    lines = "".join(f"{_hex(entries[p])}  {p}\n" for p in sorted(entries))
    return _hex(lines.encode("utf-8"))


def _write_tar(path: Path, files: dict[str, bytes], *, symlink: str | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz" if path.suffix == ".gz" else "w") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        if symlink is not None:
            link = tarfile.TarInfo(symlink)
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            tar.addfile(link)
    raw = buf.getvalue()
    path.write_bytes(raw)
    return raw


def _write_wheel(path: Path, entries: dict[str, bytes], generator: str = "bdist_wheel") -> str:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("genfacade-0.0.1.dist-info/METADATA", "Name: genfacade\nVersion: 0.0.1\n")
        zf.writestr(
            "genfacade-0.0.1.dist-info/WHEEL",
            f"Wheel-Version: 1.0\nGenerator: {generator}\n",
        )
        for name, data in entries.items():
            zf.writestr(name, data)
    return _hex(path.read_bytes())


def _base_entries() -> dict[str, bytes]:
    entries = {"genfacade/__init__.py": PY_SOURCE}
    for res_path in RESOURCE_FILES.values():
        entries[res_path] = f"data:{res_path}\n".encode()
    return entries


def _adapter_payloads() -> dict[str, bytes]:
    return {name: f"adapter:{name}\n".encode() for name in ADAPTER_NAMES}


def _make_manifest_dict(root_hashes: dict[str, object]) -> dict[str, object]:
    cases = [
        {
            "id": cid,
            "seed": seed,
            "path": f"val/{cid}.svg",
            "sha256": root_hashes["val_files"][cid],
            "text": CASE_TEXT,
            "mode": "with_openings",
        }
        for cid, seed in (("rect-000040", 40), ("rect-000058", 58))
    ]
    return {
        "schema_version": 1,
        "archive": ARCHIVE_NAME,
        "commit_sha": BASE_COMMIT,
        "tree_sha": BASE_TREE,
        "source": {
            "paths": ["genfacade", "braille", "pyproject.toml", "README.md", "LICENSE"],
            "sha256": root_hashes["source"],
            "epoch": 1797697047,
            "build_tools": ["pip==24.0", "setuptools==68.1.2", "wheel==0.42.0"],
            "build": "python3 -m pip wheel --no-build-isolation --no-deps .",
        },
        "platform": {"python": "3.12.3", "system": "Linux", "machine": "x86_64", "pip": "24.0"},
        "wheel": WHEEL_NAME,
        "wheel_sha256": root_hashes["wheel"],
        "dependencies": {DEP_WHEEL: root_hashes["dep"]},
        "resources_sha256": root_hashes["resources"],
        "release": {
            "repo": "NikonFlex/gen-facade",
            "tag": "models-v1.0",
            "assets": root_hashes["assets"],
            "adapter_files": root_hashes["adapter"],
        },
        "profile": {
            "step1": "stub",
            "step4": "data/models/layout/model.pt",
            "device": "cpu",
            "layout_seed": 0,
            "threads": 1,
            "timeout_s": {"install": 600, "run": 120, "build": 180},
        },
        "val": {
            "source": "synthetic",
            "split": "val",
            "cases": cases,
            "sha256": _canon_val_sha(cases),
        },
        "expected": {
            cid: {"06_sheet.svg": _hex(OUT_SVG), "sheet.json": _hex(OUT_JSON)}
            for cid in ("rect-000040", "rect-000058")
        },
        "run_argv": ["genfacade", "run", "{path}", "-t", "{text}", "-m", "{mode}", "-o", "{out}"],
        "reproduce": (
            "python3 -I archive_v1_legacy.py --verify-clean-venv --bundle . --out ../report"
        ),
    }


def _make_mini_env(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    bundle = tmp_path / "bundle"
    for sub in ("wh", "release", "val"):
        (bundle / sub).mkdir(parents=True)
    entries = _base_entries()
    source_bytes = _write_tar(bundle / "source.tar", {"genfacade/__init__.py": PY_SOURCE})
    wheel_sha = _write_wheel(bundle / "wh" / WHEEL_NAME, entries)
    dep_bytes = b"wheel-dep"
    (bundle / "wh" / DEP_WHEEL).write_bytes(dep_bytes)
    pt_bytes, js_bytes = b"pt-weights", b'{"cfg":1}\n'
    (bundle / "release" / "layout-model.pt").write_bytes(pt_bytes)
    (bundle / "release" / "layout-model.json").write_bytes(js_bytes)
    adapter = _adapter_payloads()
    tar_files = {f"step1-lora-v3/{k}": v for k, v in adapter.items()}
    tar_bytes = _write_tar(bundle / "release" / "step1-lora-v3.tar.gz", tar_files)
    sums = "".join(
        f"{_hex(data)}  {name}\n"
        for name, data in (
            ("layout-model.pt", pt_bytes),
            ("layout-model.json", js_bytes),
            ("step1-lora-v3.tar.gz", tar_bytes),
        )
    ).encode("utf-8")
    (bundle / "release" / "SHA256SUMS.txt").write_bytes(sums)
    for cid, payload in SVG_PAYLOADS.items():
        (bundle / "val" / f"{cid}.svg").write_bytes(payload)
    raw = _make_manifest_dict(
        {
            "source": _hex(source_bytes),
            "wheel": wheel_sha,
            "dep": _hex(dep_bytes),
            "resources": {
                prefix: _resource_hash({path: entries[path]})
                for prefix, path in RESOURCE_FILES.items()
            },
            "assets": {
                "SHA256SUMS.txt": _hex(sums),
                "layout-model.pt": _hex(pt_bytes),
                "layout-model.json": _hex(js_bytes),
                "step1-lora-v3.tar.gz": _hex(tar_bytes),
            },
            "adapter": {f"{ADAPTER_PREFIX}{k}": _hex(v) for k, v in adapter.items()},
            "val_files": {cid: _hex(data) for cid, data in SVG_PAYLOADS.items()},
        }
    )
    m_bytes = (json.dumps(raw, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (bundle / "v1_legacy_manifest.json").write_bytes(m_bytes)
    return bundle, raw


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _completed(argv: list[str], rc: int = 0, stdout: str = "", stderr: str = ""):
    return subprocess.CompletedProcess(argv, rc, stdout=stdout, stderr=stderr)


def _probe_payload(venv: Path) -> dict[str, object]:
    site = venv / "lib" / "python3.12" / "site-packages"
    return {
        "prefix": str(venv),
        "base_prefix": "/usr",
        "genfacade_file": str(site / "genfacade" / "__init__.py"),
        "genfacade_version": "0.0.1",
        "config_ok": True,
        "torch_version": "2.9.1+cpu",
        "cuda_available": False,
        "editable": False,
        "sys_path": [str(site)],
    }


def _valid_meta(manifest: object, *, date: str = "2026-12-26T00:00:00Z") -> dict[str, object]:
    return {
        "date": date,
        "generation_id": "gen-abc",
        "refusal": None,
        "step1_model": "stub",
        "step1_fallback": False,
        "layout": {"model": manifest.step4, "attempts": [{"seed": 0, "error": None}]},
        "errors": 0,
    }


def _write_case_outputs(out_dir: Path, meta: dict[str, object]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "06_sheet.svg").write_bytes(OUT_SVG)
    (out_dir / "sheet.json").write_bytes(OUT_JSON)
    _write_json(out_dir / "meta.json", meta)


def _load_mini(tmp_path: Path) -> tuple[ModuleType, Path, object]:
    mod = _load_module()
    bundle, raw = _make_mini_env(tmp_path)
    return mod, bundle, mod.validate_manifest(raw)


def _setup_case(tmp_path: Path) -> tuple[ModuleType, object, Path, Path, object]:
    mod, _, manifest = _load_mini(tmp_path)
    return mod, manifest, tmp_path / "work", tmp_path / "venv", manifest.cases[0]


def _expect_reason(mod: ModuleType, code: str, fn: object) -> None:
    with pytest.raises(mod.ArchiveError) as exc:
        fn()
    assert isinstance(exc.value, mod.ArchiveError)
    assert exc.value.reason is getattr(mod.Reason, code)


def _adapter_tar_files(extra: dict[str, bytes] | None = None) -> dict[str, bytes]:
    files = {f"step1-lora-v3/{k}": v for k, v in _adapter_payloads().items()}
    if extra:
        files.update(extra)
    return files


def test_enums_and_manifest_contract() -> None:
    mod = _load_module()
    assert {s.value for s in mod.State} == EXPECTED_STATES
    assert {r.value for r in mod.Reason} == EXPECTED_REASONS
    assert mod.BASE_COMMIT == BASE_COMMIT
    assert mod.BASE_TREE == BASE_TREE
    assert mod.MANIFEST_SHA256 == MANIFEST_SHA256
    manifest = mod.read_manifest(ROOT / "tools" / "v1_legacy_manifest.json", MANIFEST_SHA256)
    assert manifest.archive == ARCHIVE_NAME
    assert manifest.commit_sha == BASE_COMMIT
    assert manifest.tree_sha == BASE_TREE
    assert len(manifest.dependencies) == 23
    assert len(manifest.resources_sha256) == 4
    assert len(manifest.release_assets) == 4
    assert len(manifest.adapter_files) == 8
    assert manifest.val_sha256 == VAL_SHA256
    assert tuple(c.id for c in manifest.cases) == ("rect-000040", "rect-000058")
    assert manifest.step1 is mod.Step1Kind.STUB
    assert manifest.device is mod.DeviceKind.CPU
    assert all(c.mode is mod.RunMode.WITH_OPENINGS for c in manifest.cases)


@pytest.mark.parametrize(
    "mutator",
    [
        lambda d: d.pop("commit_sha"),
        lambda d: d.__setitem__("commit_sha", "0" * 40),
        lambda d: d.__setitem__("tree_sha", "1" * 40),
        lambda d: d.__setitem__("schema_version", True),
        lambda d: d.__setitem__("archive", "other"),
        lambda d: d["source"].__setitem__("sha256", "not-hex"),
        lambda d: d["profile"].__setitem__("step1", "qlora-v3"),
        lambda d: d["profile"].__setitem__("device", "cuda"),
        lambda d: d["val"]["cases"][0].__setitem__("path", "../evil.svg"),
        lambda d: d["val"]["cases"][0].__setitem__("mode", "blind"),
        lambda d: d["val"]["cases"][1].__setitem__("id", "rect-000040"),
        lambda d: d["val"].__setitem__("sha256", "2" * 64),
        lambda d: d["expected"].pop("rect-000058"),
        lambda d: d["dependencies"].__setitem__("../bad.whl", "3" * 64),
    ],
)
def test_manifest_rejected_mutations(tmp_path: Path, mutator: object) -> None:
    mod = _load_module()
    _, raw = _make_mini_env(tmp_path)
    broken = copy.deepcopy(raw)
    mutator(broken)
    path = tmp_path / "broken.json"
    body = json.dumps(broken, ensure_ascii=False).encode("utf-8")
    path.write_bytes(body)
    _expect_reason(mod, "ARCHIVE_MANIFEST_INVALID", lambda: mod.read_manifest(path, _hex(body)))


def test_manifest_rejected_digest_and_duplicates(tmp_path: Path) -> None:
    mod = _load_module()
    bundle, _ = _make_mini_env(tmp_path)
    manifest_file = bundle / "v1_legacy_manifest.json"
    _expect_reason(
        mod, "ARCHIVE_MANIFEST_INVALID", lambda: mod.read_manifest(manifest_file, "0" * 64)
    )
    dup = tmp_path / "dup.json"
    raw = b'{"schema_version": 1, "schema_version": 1}'
    dup.write_bytes(raw)
    _expect_reason(
        mod, "ARCHIVE_MANIFEST_INVALID", lambda: mod.read_manifest(dup, _hex(raw))
    )


def test_wheels_checked_by_content(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    wh_dir, tar_path = bundle / "wh", bundle / "source.tar"
    # Смена Generator в dist-info/WHEEL при тех же исходниках и ресурсах допустима.
    wheel_path = wh_dir / WHEEL_NAME
    rebuilt_sha = _write_wheel(wheel_path, _base_entries(), generator="setuptools-78")
    assert mod.check_wheels(wh_dir, tar_path, manifest)["wheel_sha256"] == rebuilt_sha
    # Лишнее колесо отвергается.
    extra = wh_dir / "extra-1.0-py3-none-any.whl"
    extra.write_bytes(b"extra")
    _expect_reason(
        mod, "ARCHIVE_WHEEL_INVALID", lambda: mod.check_wheels(wh_dir, tar_path, manifest)
    )
    extra.unlink()
    # Изменённый .py внутри колеса отвергается.
    bad_entries = {**_base_entries(), "genfacade/__init__.py": b"VALUE = 2\n"}
    _write_wheel(wheel_path, bad_entries)
    _expect_reason(
        mod, "ARCHIVE_WHEEL_INVALID", lambda: mod.check_wheels(wh_dir, tar_path, manifest)
    )


def test_source_tar_integrity(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    tar_path = bundle / "source.tar"
    mod.check_source_tar(tar_path, manifest)
    tar_path.write_bytes(b"corrupt")
    _expect_reason(
        mod, "ARCHIVE_SOURCE_INVALID", lambda: mod.check_source_tar(tar_path, manifest)
    )


def test_release_integrity_and_restore(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    rel_dir = bundle / "release"
    assert set(mod.check_release(rel_dir, manifest)) == {"SHA256SUMS.txt", *RELEASE_BINARIES}
    work = tmp_path / "work"
    assert len(mod.restore_models(rel_dir, work, manifest)) == 10
    assert (work / "data" / "models" / "layout" / "model.pt").is_file()
    assert (work / "data" / "models" / "step1-lora-v3" / "adapter_model.safetensors").is_file()
    # Порча одного байта PT отвергается.
    (rel_dir / "layout-model.pt").write_bytes(b"pt-corrupt")
    _expect_reason(mod, "ARCHIVE_RELEASE_INVALID", lambda: mod.check_release(rel_dir, manifest))


@pytest.mark.parametrize("bad_member", ["../escape.txt", "/abs.txt", "step1-lora-v3/extra.bin"])
def test_restore_rejects_unsafe_tar_members(tmp_path: Path, bad_member: str) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    rel_dir = bundle / "release"
    _write_tar(rel_dir / "step1-lora-v3.tar.gz", _adapter_tar_files({bad_member: b"bad"}))
    _expect_reason(
        mod,
        "ARCHIVE_RELEASE_INVALID",
        lambda: mod.restore_models(rel_dir, tmp_path / "work_bad", manifest),
    )


def test_restore_rejects_symlink_tar_member(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    rel_dir = bundle / "release"
    _write_tar(rel_dir / "step1-lora-v3.tar.gz", _adapter_tar_files(), symlink="step1-lora-v3/ln")
    _expect_reason(
        mod,
        "ARCHIVE_RELEASE_INVALID",
        lambda: mod.restore_models(rel_dir, tmp_path / "work_sym", manifest),
    )


def test_val_inputs_real_and_rejected(tmp_path: Path) -> None:
    mod, bundle, mini = _load_mini(tmp_path)
    real_manifest = mod.read_manifest(ROOT / "tools" / "v1_legacy_manifest.json", MANIFEST_SHA256)
    assert list(mod.check_val(ROOT / "tools" / "v1_legacy_val", real_manifest)) == [
        "rect-000040",
        "rect-000058",
    ]
    assert list(mod.check_val(bundle / "val", mini)) == ["rect-000040", "rect-000058"]
    (bundle / "val" / "rect-000040.svg").write_bytes(b"")
    _expect_reason(mod, "ARCHIVE_VAL_INVALID", lambda: mod.check_val(bundle / "val", mini))


def test_platform_check(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_module()
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(sys, "version_info", (3, 12, 9, "final", 0))
    info = mod.check_platform()
    assert info["system"] == "Linux"
    assert info["machine"] == "x86_64"
    monkeypatch.setattr(sys, "version_info", (3, 11, 8, "final", 0))
    _expect_reason(mod, "ARCHIVE_ISOLATION_INVALID", mod.check_platform)


def test_clean_env_blocks_leaks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod, _, manifest = _load_mini(tmp_path)
    polluted = (
        "GENFACADE_QWEN_ONLY",
        "GENFACADE_STEP1_ADAPTER",
        "PYTHONPATH",
        "GIT_DIR",
        "VIRTUAL_ENV",
        "HTTP_PROXY",
        "OPENAI_API_KEY",
    )
    for key in polluted:
        monkeypatch.setenv(key, f"polluted-{key}")
    venv, home = tmp_path / "venv", tmp_path / "home"
    env = mod.clean_env(venv, home, manifest)
    assert env["PATH"] == str(venv / "bin")
    assert env["HOME"] == str(home)
    assert env["GENFACADE_STEP1_ADAPTER"] == ""
    assert env["CUDA_VISIBLE_DEVICES"] == ""
    assert env["HF_HUB_OFFLINE"] == "1"
    assert env["TRANSFORMERS_OFFLINE"] == "1"
    for leaked in ("GENFACADE_QWEN_ONLY", "PYTHONPATH", "GIT_DIR", "VIRTUAL_ENV", "OPENAI_API_KEY"):
        assert leaked not in env


def test_isolated_install_success_and_rejections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object):
        calls.append(cmd)
        out = json.dumps(_probe_payload(work / "venv")) if "-c" in cmd else ""
        return _completed(cmd, stdout=out)

    monkeypatch.setattr(subprocess, "run", fake_run)
    venv, info = mod.install(bundle, work, manifest)
    assert venv == work / "venv"
    assert info["editable"] is False
    assert "--no-index" in calls[1]
    assert "--no-deps" in calls[1]
    assert "check" in calls[2]
    # Editable-установка в зонде отвергается.
    bad_probe = json.dumps({**_probe_payload(venv), "editable": True})
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: _completed(cmd, stdout=bad_probe))
    _expect_reason(mod, "ARCHIVE_ISOLATION_INVALID", lambda: mod.install(bundle, work, manifest))
    # Timeout при установке даёт ARCHIVE_TIMEOUT.

    def raise_timeout(cmd: list[str], **kw: object):
        raise subprocess.TimeoutExpired(cmd, 1)

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    _expect_reason(mod, "ARCHIVE_TIMEOUT", lambda: mod.install(bundle, work, manifest))


def test_run_case_success_allows_variable_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, manifest, work, venv, case = _setup_case(tmp_path)

    def fake_run(cmd: list[str], **kwargs: object):
        _write_case_outputs(work / "runs" / case.id, _valid_meta(manifest, date="2099-01-01"))
        return _completed(cmd)

    monkeypatch.setattr(subprocess, "run", fake_run)
    res = mod.run_case(venv, work, case, manifest)
    assert res.reason is None
    assert res.exit_code == 0
    assert res.step1_model == "stub"
    assert res.layout_model == manifest.step4


@pytest.mark.parametrize(
    "scenario",
    ["rc1", "timeout", "oserror", "refusal", "bad_step1", "bad_step4", "bad_seed", "bad_svg"],
)
def test_run_case_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scenario: str) -> None:
    mod, manifest, work, venv, case = _setup_case(tmp_path)
    expected_code = {
        "timeout": "ARCHIVE_TIMEOUT",
        "oserror": "ARCHIVE_IO_ERROR",
    }.get(scenario, "ARCHIVE_RUN_FAILED")

    def fake_run(cmd: list[str], **kwargs: object):
        if scenario == "timeout":
            raise subprocess.TimeoutExpired(cmd, 1)
        if scenario == "oserror":
            raise OSError("missing binary")
        meta = _valid_meta(manifest)
        if scenario == "refusal":
            meta["refusal"] = {"code": "bad"}
        elif scenario == "bad_step1":
            meta["step1_model"] = "qlora-v3"
        elif scenario == "bad_step4":
            meta["layout"]["model"] = "stub"
        elif scenario == "bad_seed":
            meta["layout"]["attempts"] = [{"seed": 9, "error": None}]
        out_dir = work / "runs" / case.id
        _write_case_outputs(out_dir, meta)
        if scenario == "bad_svg":
            (out_dir / "06_sheet.svg").write_bytes(b"changed")
        return _completed(cmd, rc=1 if scenario == "rc1" else 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert mod.run_case(venv, work, case, manifest).reason is getattr(mod.Reason, expected_code)


def test_transition_matrix_and_write_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_module()
    for src in mod.State:
        assert {s.value for s in mod.TRANSITIONS[src]} == EXPECTED_TRANSITIONS[src.value]
    report = mod.Report(path=tmp_path / "protocol.json", data={"ok": True})
    mod.transition(report, mod.State.CHECKING)
    assert report.state is mod.State.CHECKING
    assert json.loads(report.path.read_text("utf-8"))["state"] == "checking"
    with pytest.raises(ValueError):
        mod.transition(report, mod.State.VERIFIED)

    def fail_replace(src: object, dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)
    _expect_reason(
        mod,
        "ARCHIVE_IO_ERROR",
        lambda: mod.transition(report, mod.State.FAILED, mod.Reason.ARCHIVE_IO_ERROR),
    )
    assert report.state is mod.State.CHECKING


def test_verify_clean_venv_partial_failure_keeps_first_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_module()
    bundle, _ = _make_mini_env(tmp_path)
    m_sha = _hex((bundle / "v1_legacy_manifest.json").read_bytes())
    out = tmp_path / "report"
    monkeypatch.setattr(mod, "check_platform", lambda: {"system": "Linux", "machine": "x86_64"})
    monkeypatch.setattr(
        mod, "install", lambda b, w, m: (w / "venv", _probe_payload(w / "venv"))
    )
    calls: list[str] = []

    def fake_case(venv: Path, work: Path, case: object, manifest: object):
        calls.append(case.id)
        if case.id == "rect-000040":
            return mod.CaseResult(case.id, ["g"], 0, 0.1, "stub", manifest.step4, [], {}, None)
        return mod.CaseResult(
            case.id, ["g"], 1, 0.2, None, None, None, {}, mod.Reason.ARCHIVE_RUN_FAILED
        )

    monkeypatch.setattr(mod, "run_case", fake_case)
    rc = mod.verify_clean_venv(mod.VerifyPaths(bundle=bundle, out=out, manifest_sha256=m_sha))
    assert rc == 1
    assert calls == ["rect-000040", "rect-000058"]
    proto = json.loads((out / "protocol.json").read_text("utf-8"))
    assert proto["state"] == "failed"
    assert proto["passed_count"] == 1
    assert proto["expected_count"] == 2


def test_pack_rejects_existing_bundle_and_selftest(tmp_path: Path) -> None:
    mod = _load_module()
    existing = tmp_path / "already"
    existing.mkdir()
    paths = mod.PackPaths(tmp_path, tmp_path, tmp_path, existing)
    _expect_reason(mod, "ARCHIVE_IO_ERROR", lambda: mod.pack(paths))
    assert mod.selftest() == 0


def test_pack_snapshot_builds_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_module()
    bundle_src, _ = _make_mini_env(tmp_path / "src")
    script_dir = tmp_path / "script"
    script_dir.mkdir()
    (script_dir / "archive_v1_legacy.py").write_text("# script\n", encoding="utf-8")
    (script_dir / "v1_legacy_manifest.json").write_bytes(
        (bundle_src / "v1_legacy_manifest.json").read_bytes()
    )
    (script_dir / "v1_legacy_val").mkdir()
    for cid, payload in SVG_PAYLOADS.items():
        (script_dir / "v1_legacy_val" / f"{cid}.svg").write_bytes(payload)
    m_sha = _hex((script_dir / "v1_legacy_manifest.json").read_bytes())
    monkeypatch.setattr(mod, "SCRIPT_DIR", script_dir)
    monkeypatch.setattr(mod, "MANIFEST_SHA256", m_sha)
    repo = tmp_path / "repo"
    repo.mkdir()
    dest = tmp_path / "out_bundle"
    src_bytes = (bundle_src / "source.tar").read_bytes()
    whl_bytes = (bundle_src / "wh" / WHEEL_NAME).read_bytes()

    def fake_run(cmd: list[str], **kwargs: object):
        if "rev-parse" in cmd:
            target = BASE_COMMIT if cmd[-1].endswith("{commit}") else BASE_TREE
            return _completed(cmd, stdout=target + "\n")
        if "archive" in cmd:
            Path(cmd[cmd.index("-o") + 1]).write_bytes(src_bytes)
            return _completed(cmd)
        if "get-tar-commit-id" in cmd:
            return _completed(cmd, stdout=BASE_COMMIT + "\n")
        if "wheel" in cmd:
            out_dir = Path(cmd[cmd.index("-w") + 1])
            (out_dir / WHEEL_NAME).write_bytes(whl_bytes)
            return _completed(cmd)
        return _completed(cmd)

    monkeypatch.setattr(subprocess, "run", fake_run)
    paths = mod.PackPaths(repo, bundle_src / "release", bundle_src / "wh", dest)
    mod.pack(paths)
    assert (dest / "source.tar").is_file()
    assert (dest / "wh" / WHEEL_NAME).is_file()
    assert (dest / "release" / "SHA256SUMS.txt").is_file()
    assert (dest / "val" / "rect-000040.svg").is_file()
    assert (dest / "v1_legacy_manifest.json").is_file()


def test_cli_and_entrypoint(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_module()
    assert mod.main(["--selftest"]) == 0
    assert mod.main(["--selftest", "--pack"]) == 2
    monkeypatch.setattr(mod, "pack", lambda paths: None)
    assert mod.main(["--pack", "--release-dir", "r", "--wheelhouse", "w", "--bundle", "b"]) == 0
    monkeypatch.setattr(mod, "verify_clean_venv", lambda paths: 1)
    verify_args = [
        "--verify-clean-venv",
        "--bundle",
        "b",
        "--out",
        "o",
        "--manifest-sha256",
        "0" * 64,
    ]
    assert mod.main(verify_args) == 1
    monkeypatch.setattr(sys, "argv", ["archive_v1_legacy.py", "--selftest"])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module(MODULE_NAME, run_name="__main__")
    assert exc.value.code == 0


def test_selftest_registered() -> None:
    _load_module()
    import tools.selftests

    entry = ("archive_v1_legacy.py --selftest", MODULE_NAME)
    assert entry in tools.selftests.MODULES
    assert sum(1 for name, _ in tools.selftests.MODULES if "archive_v1_legacy" in name) == 1

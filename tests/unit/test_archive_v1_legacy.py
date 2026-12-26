"""Красные тесты консервации и проверки архива v1.0-legacy-gpt (gf#864).

Публичный контракт модуля ``tools.archive_v1_legacy`` (стандартная библиотека Python):
StrEnum (State, Reason, Step1Kind, DeviceKind, RunMode, ValSplit, ValSource), TRANSITIONS,
ArchiveError, Case, Manifest, PackPaths, VerifyPaths, CaseResult, Report, sha256,
read_manifest, validate_manifest, check_source_tar, check_wheels, check_release,
restore_models, check_val, check_platform, clean_env, install, run_case, pack,
transition, verify_clean_venv, selftest, main.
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
ENTRY_POINTS = "[console_scripts]\ngenfacade = genfacade.cli:main\n"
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
SVG_PAYLOADS = {"rect-000040": b"<svg id='r40'/>\n", "rect-000058": b"<svg id='r58'/>\n"}
OUT_SVG = b"<svg>sheet</svg>\n"
OUT_JSON = b'{"facades":[{"id":"north"}]}\n'
PY_SOURCE = b"VALUE = 1\n"
CASE_TEXT = "Одноэтажный дом в современном стиле с плоской крышей"
PYPROJECT_BYTES = b'[project.scripts]\ngenfacade = "genfacade.cli:main"\n'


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
            link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
            tar.addfile(link)
    raw = buf.getvalue()
    path.write_bytes(raw)
    return raw


def _write_wheel(
    path: Path,
    entries: dict[str, bytes],
    *,
    meta: str = "Name: genfacade\nVersion: 0.0.1\n",
    entry_points: str = ENTRY_POINTS,
) -> str:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("genfacade-0.0.1.dist-info/METADATA", meta)
        zf.writestr("genfacade-0.0.1.dist-info/WHEEL", "Wheel-Version: 1.0\nGenerator: b\n")
        zf.writestr("genfacade-0.0.1.dist-info/entry_points.txt", entry_points)
        for name, data in entries.items():
            zf.writestr(name, data)
    return _hex(path.read_bytes())


def _base_entries() -> dict[str, bytes]:
    return {
        "genfacade/__init__.py": PY_SOURCE,
        **{p: f"d:{p}\n".encode() for p in RESOURCE_FILES.values()},
    }


def _adapter_payloads() -> dict[str, bytes]:
    return {name: f"adapter:{name}\n".encode() for name in ADAPTER_NAMES}


def _manifest_cases(val_files: dict[str, str]) -> list[dict[str, object]]:
    return [
        {
            "id": cid,
            "seed": seed,
            "path": f"val/{cid}.svg",
            "sha256": val_files[cid],
            "text": CASE_TEXT,
            "mode": "with_openings",
        }
        for cid, seed in (("rect-000040", 40), ("rect-000058", 58))
    ]


def _manifest_profile() -> dict[str, object]:
    return {
        "step1": "stub",
        "step4": "data/models/layout/model.pt",
        "device": "cpu",
        "layout_seed": 0,
        "threads": 1,
        "timeout_s": {"install": 600, "run": 120, "build": 180},
    }


def _manifest_source(src_sha: str) -> dict[str, object]:
    return {
        "paths": ["genfacade", "braille", "pyproject.toml", "README.md", "LICENSE"],
        "sha256": src_sha,
        "epoch": 1797697047,
        "build_tools": ["pip==24.0"],
        "build": "python3 -m pip wheel --no-deps .",
    }


def _manifest_release(hashes: dict[str, object]) -> dict[str, object]:
    return {
        "repo": "NikonFlex/gen-facade",
        "tag": "models-v1.0",
        "assets": hashes["assets"],
        "adapter_files": hashes["adapter"],
    }


def _make_manifest_dict(hashes: dict[str, object]) -> dict[str, object]:
    cases = _manifest_cases(hashes["val_files"])
    expected = {
        cid: {"06_sheet.svg": _hex(OUT_SVG), "sheet.json": _hex(OUT_JSON)}
        for cid in ("rect-000040", "rect-000058")
    }
    return {
        "schema_version": 1,
        "archive": ARCHIVE_NAME,
        "commit_sha": BASE_COMMIT,
        "tree_sha": BASE_TREE,
        "source": _manifest_source(hashes["source"]),
        "platform": {"python": "3.12.3", "system": "Linux", "machine": "x86_64", "pip": "24.0"},
        "wheel": WHEEL_NAME,
        "wheel_sha256": hashes["wheel"],
        "dependencies": {DEP_WHEEL: hashes["dep"]},
        "resources_sha256": hashes["resources"],
        "release": _manifest_release(hashes),
        "profile": _manifest_profile(),
        "val": {
            "source": "synthetic",
            "split": "val",
            "cases": cases,
            "sha256": _canon_val_sha(cases),
        },
        "expected": expected,
        "run_argv": ["genfacade", "run", "{path}", "-t", "{text}", "-m", "{mode}", "-o", "{out}"],
        "reproduce": "python3 -I archive_v1_legacy.py --verify-clean-venv --bundle . --out ../r",
    }


def _write_val_files(val_dir: Path) -> dict[str, str]:
    for cid, payload in SVG_PAYLOADS.items():
        (val_dir / f"{cid}.svg").write_bytes(payload)
    return {cid: _hex(d) for cid, d in SVG_PAYLOADS.items()}


def _write_release_dir(rel_dir: Path) -> tuple[dict[str, str], dict[str, str]]:
    pt, js = b"pt-weights", b'{"cfg":1}\n'
    (rel_dir / "layout-model.pt").write_bytes(pt)
    (rel_dir / "layout-model.json").write_bytes(js)
    adapter = _adapter_payloads()
    tar_bytes = _write_tar(
        rel_dir / "step1-lora-v3.tar.gz", {f"step1-lora-v3/{k}": v for k, v in adapter.items()}
    )
    sums = "".join(
        f"{_hex(d)}  {n}\n"
        for n, d in (
            ("layout-model.pt", pt),
            ("layout-model.json", js),
            ("step1-lora-v3.tar.gz", tar_bytes),
        )
    ).encode()
    (rel_dir / "SHA256SUMS.txt").write_bytes(sums)
    assets = {
        "SHA256SUMS.txt": _hex(sums),
        "layout-model.pt": _hex(pt),
        "layout-model.json": _hex(js),
        "step1-lora-v3.tar.gz": _hex(tar_bytes),
    }
    return assets, {f"{ADAPTER_PREFIX}{k}": _hex(v) for k, v in adapter.items()}


def _make_mini_env(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    bundle = tmp_path / "bundle"
    for sub in ("wh", "release", "val"):
        (bundle / sub).mkdir(parents=True)
    entries = _base_entries()
    tar_files = {"genfacade/__init__.py": PY_SOURCE, "pyproject.toml": PYPROJECT_BYTES}
    src_bytes = _write_tar(bundle / "source.tar", tar_files)
    wheel_sha = _write_wheel(bundle / "wh" / WHEEL_NAME, entries)
    (bundle / "wh" / DEP_WHEEL).write_bytes(b"wheel-dep")
    assets, adapter = _write_release_dir(bundle / "release")
    val_files = _write_val_files(bundle / "val")
    res = {p: _resource_hash({fp: entries[fp]}) for p, fp in RESOURCE_FILES.items()}
    raw = _make_manifest_dict(
        {
            "source": _hex(src_bytes),
            "wheel": wheel_sha,
            "dep": _hex(b"wheel-dep"),
            "resources": res,
            "assets": assets,
            "adapter": adapter,
            "val_files": val_files,
        }
    )
    body = (json.dumps(raw, ensure_ascii=False, indent=2) + "\n").encode()
    (bundle / "v1_legacy_manifest.json").write_bytes(body)
    return bundle, raw


def _mutate_meta(meta: dict[str, object], scenario: str) -> dict[str, object]:
    if scenario == "refusal":
        meta["refusal"] = {"code": "bad"}
    elif scenario == "bad_step1":
        meta["step1_model"] = "qlora-v3"
    elif scenario == "bad_step4":
        meta["layout"]["model"] = "stub"
    elif scenario == "bad_seed":
        meta["layout"]["attempts"] = [{"seed": 9, "error": None}]
    elif scenario == "null_attempt":
        meta["layout"]["attempts"] = [None]
    elif scenario == "errors_nonzero":
        meta["errors"] = 1
    return meta


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _completed(argv: list[str], rc: int = 0, stdout: str = "", stderr: str = ""):
    return subprocess.CompletedProcess(argv, rc, stdout=stdout, stderr=stderr)


def _probe_payload(venv: Path, **overrides: object) -> dict[str, object]:
    site = venv / "lib" / "python3.12" / "site-packages"
    base: dict[str, object] = {
        "prefix": str(venv),
        "base_prefix": "/usr",
        "python": "3.12.3",
        "pip": "24.0",
        "genfacade_file": str(site / "genfacade" / "__init__.py"),
        "genfacade_version": "0.0.1",
        "config_ok": True,
        "torch_version": "2.9.1+cpu",
        "cuda_available": False,
        "editable": False,
        "include_system_site_packages": False,
        "packages": ["genfacade==0.0.1"],
        "sys_path": [str(site)],
    }
    base.update(overrides)
    return base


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
    assert exc.value.reason is getattr(mod.Reason, code)


def _adapter_tar_files(extra: dict[str, bytes] | None = None) -> dict[str, bytes]:
    files = {f"step1-lora-v3/{k}": v for k, v in _adapter_payloads().items()}
    if extra:
        files.update(extra)
    return files


def _make_script_dir(tmp_path: Path, bundle_src: Path) -> tuple[Path, str]:
    script_dir = tmp_path / "script"
    script_dir.mkdir()
    (script_dir / "archive_v1_legacy.py").write_text("# script\n", encoding="utf-8")
    (script_dir / "v1_legacy_manifest.json").write_bytes(
        (bundle_src / "v1_legacy_manifest.json").read_bytes()
    )
    (script_dir / "v1_legacy_val").mkdir()
    for cid, payload in SVG_PAYLOADS.items():
        (script_dir / "v1_legacy_val" / f"{cid}.svg").write_bytes(payload)
    return script_dir, _hex((script_dir / "v1_legacy_manifest.json").read_bytes())


def _fake_pack_run(src_bytes: bytes, whl_bytes: bytes, *, fail_cmd: str = ""):
    def runner(cmd: list[str], **kwargs: object):
        if fail_cmd == "timeout" and "get-tar-commit-id" in cmd:
            raise subprocess.TimeoutExpired(cmd, 1)
        if fail_cmd and fail_cmd in cmd:
            out = BASE_COMMIT + "\n" if "get-tar-commit-id" in cmd else ""
            return _completed(cmd, rc=1, stdout=out, stderr="git fail")
        if "rev-parse" in cmd:
            target = BASE_COMMIT if cmd[-1].endswith("{commit}") else BASE_TREE
            return _completed(cmd, stdout=target + "\n")
        if "archive" in cmd:
            Path(cmd[cmd.index("-o") + 1]).write_bytes(src_bytes)
        elif "get-tar-commit-id" in cmd:
            assert kwargs.get("timeout")
            return _completed(cmd, stdout=BASE_COMMIT + "\n")
        elif "wheel" in cmd:
            (Path(cmd[cmd.index("-w") + 1]) / WHEEL_NAME).write_bytes(whl_bytes)
        return _completed(cmd)

    return runner


def test_enums_and_manifest_contract() -> None:
    mod = _load_module()
    assert {s.value for s in mod.State} == EXPECTED_STATES
    assert {r.value for r in mod.Reason} == EXPECTED_REASONS
    assert (mod.BASE_COMMIT, mod.BASE_TREE, mod.MANIFEST_SHA256) == (
        BASE_COMMIT,
        BASE_TREE,
        MANIFEST_SHA256,
    )
    manifest = mod.read_manifest(ROOT / "tools" / "v1_legacy_manifest.json", MANIFEST_SHA256)
    assert manifest.archive == ARCHIVE_NAME and manifest.val_sha256 == VAL_SHA256
    assert (len(manifest.dependencies), len(manifest.resources_sha256)) == (23, 4)
    assert (len(manifest.release_assets), len(manifest.adapter_files)) == (4, 8)
    assert tuple(c.id for c in manifest.cases) == ("rect-000040", "rect-000058")
    assert manifest.step1 is mod.Step1Kind.STUB and manifest.device is mod.DeviceKind.CPU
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
        lambda d: d.pop("platform"),
        lambda d: d["source"].pop("build"),
        lambda d: d.__setitem__("run_argv", []),
        lambda d: d.__setitem__("wheel_sha256", "wrong"),
        lambda d: d.__setitem__("source", None),
        lambda d: d["profile"].__setitem__("layout_seed", "zero"),
        lambda d: d["profile"].__setitem__("timeout_s", {}),
        lambda d: d["profile"]["timeout_s"].__setitem__("run", 0),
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
    mf = bundle / "v1_legacy_manifest.json"
    _expect_reason(mod, "ARCHIVE_MANIFEST_INVALID", lambda: mod.read_manifest(mf, "0" * 64))
    dup = tmp_path / "dup.json"
    raw = b'{"schema_version": 1, "schema_version": 1}'
    dup.write_bytes(raw)
    _expect_reason(mod, "ARCHIVE_MANIFEST_INVALID", lambda: mod.read_manifest(dup, _hex(raw)))


def _expect_wheel_invalid(mod: ModuleType, bundle: Path, manifest: object) -> None:
    fn = lambda: mod.check_wheels(bundle / "wh", bundle / "source.tar", manifest)  # noqa: E731
    _expect_reason(mod, "ARCHIVE_WHEEL_INVALID", fn)


def test_wheels_checked_by_content(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    whl = bundle / "wh" / WHEEL_NAME
    rebuilt_sha = _write_wheel(whl, _base_entries())
    assert (
        mod.check_wheels(bundle / "wh", bundle / "source.tar", manifest)["wheel_sha256"]
        == rebuilt_sha
    )
    extra = bundle / "wh" / "extra-1.0-py3-none-any.whl"
    extra.write_bytes(b"extra")
    _expect_wheel_invalid(mod, bundle, manifest)
    extra.unlink()
    _write_wheel(whl, {**_base_entries(), "genfacade/__init__.py": b"VALUE = 2\n"})
    _expect_wheel_invalid(mod, bundle, manifest)


def test_wheel_rejects_bad_zip_metadata_and_entry_points(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    whl = bundle / "wh" / WHEEL_NAME
    _write_wheel(whl, _base_entries(), meta="Name: genfacade-extra\nVersion: 0.0.10\n")
    _expect_wheel_invalid(mod, bundle, manifest)
    _write_wheel(whl, _base_entries(), entry_points="[console_scripts]\n")
    _expect_wheel_invalid(mod, bundle, manifest)
    _write_wheel(whl, _base_entries(), entry_points="not-an-ini-header\n")
    _expect_wheel_invalid(mod, bundle, manifest)
    whl.write_bytes(b"not-a-zip")
    _expect_wheel_invalid(mod, bundle, manifest)
    _expect_reason(
        mod,
        "ARCHIVE_WHEEL_INVALID",
        lambda: mod.check_wheels(bundle / "missing_wh", bundle / "source.tar", manifest),
    )


def test_source_tar_integrity(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    tar_path = bundle / "source.tar"
    mod.check_source_tar(tar_path, manifest)
    tar_path.write_bytes(b"corrupt")
    _expect_reason(mod, "ARCHIVE_SOURCE_INVALID", lambda: mod.check_source_tar(tar_path, manifest))


def test_release_integrity_and_restore(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    rel_dir, work = bundle / "release", tmp_path / "work"
    assert set(mod.check_release(rel_dir, manifest)) == {"SHA256SUMS.txt", *RELEASE_BINARIES}
    assert len(mod.restore_models(rel_dir, work, manifest)) == 10
    assert (work / "data" / "models" / "layout" / "model.pt").is_file()
    (rel_dir / "layout-model.json").write_bytes(b"bad-json")
    _expect_reason(
        mod,
        "ARCHIVE_RELEASE_INVALID",
        lambda: mod.restore_models(rel_dir, tmp_path / "w2", manifest),
    )
    (rel_dir / "layout-model.pt").write_bytes(b"pt-corrupt")
    _expect_reason(mod, "ARCHIVE_RELEASE_INVALID", lambda: mod.check_release(rel_dir, manifest))


@pytest.mark.parametrize("bad_member", ["../escape.txt", "/abs.txt", "step1-lora-v3/extra.bin"])
def test_restore_rejects_unsafe_tar_members(tmp_path: Path, bad_member: str) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    _write_tar(
        bundle / "release" / "step1-lora-v3.tar.gz", _adapter_tar_files({bad_member: b"bad"})
    )
    _expect_reason(
        mod,
        "ARCHIVE_RELEASE_INVALID",
        lambda: mod.restore_models(bundle / "release", tmp_path / "w", manifest),
    )


def test_restore_rejects_symlink_tar_member(tmp_path: Path) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    _write_tar(
        bundle / "release" / "step1-lora-v3.tar.gz",
        _adapter_tar_files(),
        symlink="step1-lora-v3/ln",
    )
    _expect_reason(
        mod,
        "ARCHIVE_RELEASE_INVALID",
        lambda: mod.restore_models(bundle / "release", tmp_path / "w", manifest),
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
    assert info["system"] == "Linux" and info["machine"] == "x86_64"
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
        "OPENAI_API_KEY",
    )
    for key in polluted:
        monkeypatch.setenv(key, f"polluted-{key}")
    env = mod.clean_env(tmp_path / "venv", tmp_path / "home", manifest)
    assert env["PATH"] == str(tmp_path / "venv" / "bin") and env["GENFACADE_STEP1_ADAPTER"] == ""
    assert env["CUDA_VISIBLE_DEVICES"] == "" and env["HF_HUB_OFFLINE"] == "1"
    for leaked in ("GENFACADE_QWEN_ONLY", "PYTHONPATH", "GIT_DIR", "VIRTUAL_ENV", "OPENAI_API_KEY"):
        assert leaked not in env


def test_isolated_install_success_and_rejections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    calls: list[list[str]] = []
    envs: list[object] = []

    def fake_run(cmd: list[str], **kwargs: object):
        calls.append(cmd)
        envs.append(kwargs.get("env"))
        out = json.dumps(_probe_payload(work / "venv")) if "-c" in cmd else ""
        return _completed(cmd, stdout=out)

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("PYTHONPATH", "/evil")
    venv, info = mod.install(bundle, work, manifest)
    assert venv == work / "venv" and info["editable"] is False
    assert "--no-index" in calls[1] and "--no-deps" in calls[1] and "check" in calls[2]
    assert all(isinstance(e, dict) and "PYTHONPATH" not in e for e in envs)
    bad = json.dumps(_probe_payload(venv, editable=True))
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: _completed(cmd, stdout=bad))
    _expect_reason(mod, "ARCHIVE_ISOLATION_INVALID", lambda: mod.install(bundle, work, manifest))

    def raise_timeout(cmd: list[str], **kw: object):
        raise subprocess.TimeoutExpired(cmd, 1)

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    _expect_reason(mod, "ARCHIVE_TIMEOUT", lambda: mod.install(bundle, work, manifest))


@pytest.mark.parametrize(
    "bad_kind",
    [
        "sys_path_git",
        "sys_path_site",
        "sys_path_dist",
        "wrong_prefix",
        "wrong_version",
        "system_site",
    ],
)
def test_install_rejects_probe_leaks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_kind: str
) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    work, git_root = tmp_path / "work", tmp_path / "repo"
    work.mkdir()
    (git_root / ".git").mkdir(parents=True)
    ext_site = tmp_path / "other" / "lib" / "python3.12" / "site-packages"
    ext_dist = tmp_path / "other" / "dist-packages"
    ext_site.mkdir(parents=True)
    ext_dist.mkdir(parents=True)
    overrides = {
        "sys_path_git": {"sys_path": [str(git_root / "src")]},
        "sys_path_site": {"sys_path": [str(ext_site)]},
        "sys_path_dist": {"sys_path": [str(ext_dist)]},
        "wrong_prefix": {"prefix": str(tmp_path / "other_venv")},
        "wrong_version": {"genfacade_version": "9.9.9"},
        "system_site": {"include_system_site_packages": True},
    }[bad_kind]
    out = json.dumps(_probe_payload(work / "venv", **overrides))
    monkeypatch.setattr(
        subprocess, "run", lambda cmd, **kw: _completed(cmd, stdout=out if "-c" in cmd else "")
    )
    _expect_reason(mod, "ARCHIVE_ISOLATION_INVALID", lambda: mod.install(bundle, work, manifest))


def test_install_rejects_work_inside_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod, bundle, manifest = _load_mini(tmp_path)
    git_work = tmp_path / "checkout" / "work"
    (tmp_path / "checkout" / ".git").mkdir(parents=True)
    git_work.mkdir()
    calls: list[list[str]] = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    _expect_reason(
        mod, "ARCHIVE_ISOLATION_INVALID", lambda: mod.install(bundle, git_work, manifest)
    )
    assert calls == []


def test_run_case_success_allows_variable_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, manifest, work, venv, case = _setup_case(tmp_path)
    out_dir = work / "runs" / case.id

    def ok_proc(cmd: list[str], **kw: object):
        _write_case_outputs(out_dir, _valid_meta(manifest, date="2099-01-01"))
        return _completed(cmd, stdout="ok-out", stderr="ok-err")

    monkeypatch.setattr(subprocess, "run", ok_proc)
    res = mod.run_case(venv, work, case, manifest)
    assert res.reason is None and res.exit_code == 0 and res.layout_model == manifest.step4
    assert mod.Step1Kind(res.step1_model) is mod.Step1Kind.STUB
    assert (out_dir / "stdout.txt").read_text("utf-8") == "ok-out"


@pytest.mark.parametrize(
    "spec",
    [
        ("rc1", "ARCHIVE_RUN_FAILED", "nonzero_exit"),
        ("timeout", "ARCHIVE_TIMEOUT", "run_timeout"),
        ("oserror", "ARCHIVE_IO_ERROR", "missing binary"),
        ("refusal", "ARCHIVE_RUN_FAILED", "meta_refusal"),
        ("bad_step1", "ARCHIVE_RUN_FAILED", "meta_step1_mismatch"),
        ("bad_step4", "ARCHIVE_RUN_FAILED", "meta_step4_mismatch"),
        ("bad_seed", "ARCHIVE_RUN_FAILED", "meta_attempt_invalid"),
        ("null_attempt", "ARCHIVE_RUN_FAILED", "meta_attempt_invalid"),
        ("errors_nonzero", "ARCHIVE_RUN_FAILED", "meta_validation_errors"),
        ("bad_svg", "ARCHIVE_RUN_FAILED", "output_mismatch"),
    ],
)
def test_run_case_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, spec: tuple[str, str, str]
) -> None:
    scenario, expected_code, expected_detail = spec
    mod, manifest, work, venv, case = _setup_case(tmp_path)

    def fake_run(cmd: list[str], **kwargs: object):
        if scenario == "timeout":
            raise subprocess.TimeoutExpired(cmd, 1)
        if scenario == "oserror":
            raise OSError("missing binary")
        _write_case_outputs(work / "runs" / case.id, _mutate_meta(_valid_meta(manifest), scenario))
        if scenario == "bad_svg":
            (work / "runs" / case.id / "06_sheet.svg").write_bytes(b"changed")
        return _completed(cmd, rc=1 if scenario == "rc1" else 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    res = mod.run_case(venv, work, case, manifest)
    assert res.reason is getattr(mod.Reason, expected_code)
    assert res.detail == expected_detail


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
    monkeypatch.setattr(os, "replace", lambda s, d: (_ for _ in ()).throw(OSError("disk full")))
    _expect_reason(
        mod,
        "ARCHIVE_IO_ERROR",
        lambda: mod.transition(report, mod.State.FAILED, mod.Reason.ARCHIVE_IO_ERROR),
    )
    assert report.state is mod.State.CHECKING


def _stub_verify(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[ModuleType, Path, object, str]:
    mod = _load_module()
    bundle, raw = _make_mini_env(tmp_path)
    m_sha = _hex((bundle / "v1_legacy_manifest.json").read_bytes())
    plat = {"system": "Linux", "machine": "x86_64", "python": "3.12.3"}
    monkeypatch.setattr(mod, "check_platform", lambda: plat)
    monkeypatch.setattr(mod, "install", lambda b, w, m: (w / "venv", _probe_payload(w / "venv")))
    return mod, bundle, mod.validate_manifest(raw), m_sha


def _setup_pack(
    tmp_path: Path, mod: ModuleType, monkeypatch: pytest.MonkeyPatch, *, fail_cmd: str = ""
) -> tuple[Path, Path]:
    bundle_src, _ = _make_mini_env(tmp_path / "src")
    script_dir, m_sha = _make_script_dir(tmp_path, bundle_src)
    monkeypatch.setattr(mod, "SCRIPT_DIR", script_dir)
    monkeypatch.setattr(mod, "MANIFEST_SHA256", m_sha)
    repo = tmp_path / "repo"
    repo.mkdir()
    src_b = (bundle_src / "source.tar").read_bytes()
    whl_b = (bundle_src / "wh" / WHEEL_NAME).read_bytes()
    monkeypatch.setattr(subprocess, "run", _fake_pack_run(src_b, whl_b, fail_cmd=fail_cmd))
    return repo, bundle_src


def test_verify_path_guards_do_not_write(tmp_path: Path) -> None:
    mod = _load_module()
    bundle, _ = _make_mini_env(tmp_path)
    m_sha = _hex((bundle / "v1_legacy_manifest.json").read_bytes())
    existing = tmp_path / "existing"
    existing.mkdir()
    sentinel = existing / "protocol.json"
    sentinel.write_bytes(b'{"keep": true}\n')
    assert mod.verify_clean_venv(mod.VerifyPaths(bundle, existing, m_sha)) == 1
    assert sentinel.read_bytes() == b'{"keep": true}\n'
    git_dir = tmp_path / "checkout"
    (git_dir / ".git").mkdir(parents=True)
    assert mod.verify_clean_venv(mod.VerifyPaths(bundle, git_dir / "out", m_sha)) == 1
    assert not (git_dir / "out").exists()
    inside = bundle / "inside"
    assert mod.verify_clean_venv(mod.VerifyPaths(bundle, inside, m_sha)) == 1
    assert not inside.exists()


def test_verify_rejects_bundle_symlink_and_corrupt_restored_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, bundle, _, m_sha = _stub_verify(monkeypatch, tmp_path)
    bad_bundle = tmp_path / "sym_bundle"
    bad_bundle.mkdir()
    (bad_bundle / "link").symlink_to("/etc/passwd")
    assert mod.verify_clean_venv(mod.VerifyPaths(bad_bundle, tmp_path / "sym_out", m_sha)) == 1
    orig_restore = mod.restore_models

    def corrupt_restore(rel_dir: Path, work: Path, manifest: object) -> dict[str, str]:
        data = orig_restore(rel_dir, work, manifest)
        (work / "data" / "models" / "layout" / "model.json").write_bytes(b"corrupt")
        return {**data, "data/models/layout/model.json": _hex(b"corrupt")}

    monkeypatch.setattr(mod, "restore_models", corrupt_restore)
    called: list[str] = []
    monkeypatch.setattr(mod, "run_case", lambda *a: called.append("ran"))
    out = tmp_path / "corrupt_report"
    assert mod.verify_clean_venv(mod.VerifyPaths(bundle, out, m_sha)) == 1
    assert called == []
    proto = json.loads((out / "protocol.json").read_text("utf-8"))
    assert proto["state"] == "failed" and proto["reason"] == "archive_release_invalid"


def test_verify_clean_venv_partial_failure_keeps_first_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, bundle, _, m_sha = _stub_verify(monkeypatch, tmp_path)
    out = tmp_path / "report"
    calls: list[str] = []

    def fake_case(venv: Path, work: Path, case: object, manifest: object):
        calls.append(case.id)
        if case.id == "rect-000040":
            return mod.CaseResult(case.id, ["g"], 0, 0.1, "stub", manifest.step4, [], {}, None)
        return mod.CaseResult(
            case.id, ["g"], 1, 0.2, None, None, None, {}, mod.Reason.ARCHIVE_RUN_FAILED
        )

    monkeypatch.setattr(mod, "run_case", fake_case)
    assert mod.verify_clean_venv(mod.VerifyPaths(bundle, out, m_sha)) == 1
    assert calls == ["rect-000040", "rect-000058"]
    proto = json.loads((out / "protocol.json").read_text("utf-8"))
    assert (proto["state"], proto["passed_count"], proto["expected_count"]) == ("failed", 1, 2)
    assert (proto["python"], proto["pip"], proto["packages"]) == (
        "3.12.3",
        "24.0",
        ["genfacade==0.0.1"],
    )


def test_verify_keeps_first_case_on_truncated_meta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, bundle, manifest, m_sha = _stub_verify(monkeypatch, tmp_path)

    def fake_proc(cmd: list[str], **kwargs: object):
        out_dir = Path(cmd[cmd.index("-o") + 1])
        if "rect-000040" in out_dir.name:
            _write_case_outputs(out_dir, _valid_meta(manifest))
        else:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "meta.json").write_text("{", encoding="utf-8")
        return _completed(cmd)

    monkeypatch.setattr(subprocess, "run", fake_proc)
    out = tmp_path / "trunc_report"
    assert mod.verify_clean_venv(mod.VerifyPaths(bundle, out, m_sha)) == 1
    proto = json.loads((out / "protocol.json").read_text("utf-8"))
    assert (proto["state"], proto["passed_count"], len(proto["cases"])) == ("failed", 1, 2)
    assert (out / "runs" / "rect-000040" / "06_sheet.svg").is_file()
    assert proto["cases"][1]["detail"]


def test_verify_house_timeout_sets_timed_out_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, bundle, _, m_sha = _stub_verify(monkeypatch, tmp_path)
    monkeypatch.setattr(
        mod,
        "run_case",
        lambda v, w, c, m: mod.CaseResult(
            c.id, ["g"], None, 0.1, None, None, None, {}, mod.Reason.ARCHIVE_TIMEOUT
        ),
    )
    tout = tmp_path / "timeout_report"
    assert mod.verify_clean_venv(mod.VerifyPaths(bundle, tout, m_sha)) == 1
    tproto = json.loads((tout / "protocol.json").read_text("utf-8"))
    assert (tproto["state"], tproto["reason"]) == ("timed_out", "archive_timeout")


def test_pack_rejects_existing_bundle_and_selftest(tmp_path: Path) -> None:
    mod = _load_module()
    existing = tmp_path / "already"
    existing.mkdir()
    _expect_reason(
        mod,
        "ARCHIVE_IO_ERROR",
        lambda: mod.pack(mod.PackPaths(tmp_path, tmp_path, tmp_path, existing)),
    )
    assert mod.selftest() == 0


def test_pack_snapshot_builds_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_module()
    repo, bundle_src = _setup_pack(tmp_path, mod, monkeypatch)
    dest = tmp_path / "out_bundle"
    mod.pack(mod.PackPaths(repo, bundle_src / "release", bundle_src / "wh", dest))
    assert (dest / "source.tar").is_file() and (dest / "wh" / WHEEL_NAME).is_file()
    assert (dest / "release" / "SHA256SUMS.txt").is_file()
    assert (dest / "val" / "rect-000040.svg").is_file()
    assert (dest / "v1_legacy_manifest.json").is_file()


@pytest.mark.parametrize(
    ("fail_cmd", "expected"),
    [
        ("rev-parse", "ARCHIVE_SOURCE_INVALID"),
        ("get-tar-commit-id", "ARCHIVE_SOURCE_INVALID"),
        ("timeout", "ARCHIVE_TIMEOUT"),
    ],
)
def test_pack_checks_git_errors_and_timeouts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail_cmd: str, expected: str
) -> None:
    mod = _load_module()
    repo, bundle_src = _setup_pack(tmp_path, mod, monkeypatch, fail_cmd=fail_cmd)
    paths = mod.PackPaths(repo, bundle_src / "release", bundle_src / "wh", tmp_path / "b")
    _expect_reason(mod, expected, lambda: mod.pack(paths))


def _dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait(timeout=10)
    assert proc.pid > 0
    return proc.pid


def _full_protocol(owner: object, state: str = "running", **extra: object) -> dict[str, object]:
    data: dict[str, object] = {
        "schema_version": 1,
        "archive": ARCHIVE_NAME,
        "state": state,
        "owner_pid": owner,
        "passed_count": 1,
        "expected_count": 2,
        "cases": [{"id": "rect-000040", "reason": None}],
        "detail": "",
    }
    data.update(extra)
    return data


def _write_atomic(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(payload)
    os.replace(tmp, path)


def test_verify_recover_interrupted(tmp_path: Path) -> None:
    mod = _load_module()
    dead = _dead_pid()
    stale_dir = tmp_path / "stale"
    _write_json(stale_dir / "protocol.json", _full_protocol(dead, "installing"))
    assert mod.main(["--recover-interrupted", "--out", str(stale_dir)]) == 0
    stale = json.loads((stale_dir / "protocol.json").read_text("utf-8"))
    assert (stale["state"], stale["reason"], stale["detail"], stale["passed_count"]) == (
        "failed",
        "archive_io_error",
        "interrupted_owner_dead",
        1,
    )
    for label, payload in (
        ("live", _full_protocol(os.getpid(), "running")),
        ("done", _full_protocol(dead, "verified")),
    ):
        folder = tmp_path / label
        _write_json(folder / "protocol.json", payload)
        before = (folder / "protocol.json").read_bytes()
        assert mod.main(["--recover-interrupted", "--out", str(folder)]) == 1
        assert (folder / "protocol.json").read_bytes() == before


def test_recover_rejects_toctou_race_to_verified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_module()
    dead = _dead_pid()
    out_dir = tmp_path / "race"
    proto = out_dir / "protocol.json"
    _write_json(proto, _full_protocol(dead, "running", passed_count=1))
    done_raw = json.dumps(
        _full_protocol(dead, "verified", passed_count=2), ensure_ascii=False
    ).encode("utf-8")

    def race_alive(pid: int) -> bool:
        _write_atomic(proto, done_raw)
        return False

    monkeypatch.setattr(mod, "_pid_alive", race_alive)
    assert mod.recover_interrupted(out_dir) == 1
    assert proto.read_bytes() == done_raw


@pytest.mark.parametrize(
    "case",
    [
        "missing_pid",
        "str_live_pid",
        "bool_pid",
        "zero_pid",
        "neg_pid",
        "other_archive",
        "init_state",
    ],
)
def test_recover_rejects_invalid_owner_archive_and_state(tmp_path: Path, case: str) -> None:
    mod = _load_module()
    dead = _dead_pid()
    overrides = {
        "missing_pid": _full_protocol(dead, "running"),
        "str_live_pid": _full_protocol(str(os.getpid()), "running"),
        "bool_pid": _full_protocol(True, "running"),
        "zero_pid": _full_protocol(0, "running"),
        "neg_pid": _full_protocol(-5, "running"),
        "other_archive": _full_protocol(dead, "running", archive="other"),
        "init_state": _full_protocol(dead, "init"),
    }
    payload = overrides[case]
    if case == "missing_pid":
        del payload["owner_pid"]
    out_dir = tmp_path / case
    proto = out_dir / "protocol.json"
    _write_json(proto, payload)
    before = proto.read_bytes()
    assert mod.recover_interrupted(out_dir) == 1
    assert proto.read_bytes() == before


def test_recover_rejects_missing_and_corrupt_json(tmp_path: Path) -> None:
    mod = _load_module()
    assert mod.recover_interrupted(tmp_path / "absent") == 1
    corrupt_dir = tmp_path / "corrupt"
    corrupt_dir.mkdir()
    proto = corrupt_dir / "protocol.json"
    proto.write_bytes(b"{")
    assert mod.recover_interrupted(corrupt_dir) == 1
    assert proto.read_bytes() == b"{"


def _ok_case_result(mod: ModuleType, case: object, manifest: object) -> object:
    return mod.CaseResult(case.id, ["g"], 0, 0.1, "stub", manifest.step4, [], {}, None)


def test_verify_copy_case_oserror_transitions_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod, bundle, _, m_sha = _stub_verify(monkeypatch, tmp_path)
    copies: list[str] = []

    def fail_second_copy(work: Path, out_dir: Path, case_id: str) -> None:
        copies.append(case_id)
        if len(copies) == 2:
            raise OSError("disk full")

    monkeypatch.setattr(mod, "_copy_case_run", fail_second_copy)
    monkeypatch.setattr(mod, "run_case", lambda v, w, c, m: _ok_case_result(mod, c, m))
    out = tmp_path / "copy_fail"
    assert mod.verify_clean_venv(mod.VerifyPaths(bundle, out, m_sha)) == 1
    proto = json.loads((out / "protocol.json").read_text("utf-8"))
    assert (proto["state"], proto["reason"], proto["passed_count"]) == (
        "failed",
        "archive_io_error",
        1,
    )


def test_cli_pack_error_no_traceback(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mod = _load_module()
    existing = tmp_path / "exists"
    existing.mkdir()
    args = ["--pack", "--release-dir", "r", "--wheelhouse", "w", "--bundle", str(existing)]
    assert mod.main(args) == 1
    err = capsys.readouterr().err
    assert "archive_io_error" in err and "Traceback" not in err


def test_cli_and_entrypoint(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_module()
    assert mod.main(["--selftest"]) == 0 and mod.main(["--selftest", "--pack"]) == 2
    assert mod.main(["--verify-clean-venv"]) == 2 and mod.main(["--pack"]) == 2
    assert mod.main(["--recover-interrupted"]) == 2
    monkeypatch.setattr(mod, "pack", lambda paths: None)
    assert mod.main(["--pack", "--release-dir", "r", "--wheelhouse", "w", "--bundle", "b"]) == 0
    monkeypatch.setattr(mod, "verify_clean_venv", lambda paths: 1)
    assert (
        mod.main(
            ["--verify-clean-venv", "--bundle", "b", "--out", "o", "--manifest-sha256", "0" * 64]
        )
        == 1
    )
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

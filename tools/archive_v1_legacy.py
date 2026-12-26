#!/usr/bin/env python3
"""Консервация и автономная проверка архива v1.0-legacy-gpt (gf#864).

Только стандартная библиотека Python. Работает автономно под ``python3 -I``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_COMMIT = "4c930ba636c64595d09418e3643daa7db1e3c654"
BASE_TREE = "71fa38903f2ba2ede9352638bc35209f40c01b36"
ARCHIVE_NAME = "v1.0-legacy-gpt"
MANIFEST_FILENAME = "v1_legacy_manifest.json"
MANIFEST_SHA256 = "bf887fc8b6aa999376401eb29a4061c98a930daf18b13550e88c833e8c7832ce"
VAL_SHA256 = "44aee6103bdb6192812b82c8127ddc0f3fc46e30802b97192c1b91f34d4a0d79"
VAL_DIRNAME = "v1_legacy_val"
EXPECTED_CASE_IDS = ("rect-000040", "rect-000058")
EXPECTED_ASSETS = (
    "SHA256SUMS.txt",
    "layout-model.pt",
    "layout-model.json",
    "step1-lora-v3.tar.gz",
)
EXPECTED_OUTPUTS = ("06_sheet.svg", "sheet.json")
ADAPTER_PREFIX = "data/models/step1-lora-v3/"
TAR_ADAPTER_PREFIX = "step1-lora-v3/"
HEX_CHARS = frozenset("0123456789abcdef")
_PROBE_SCRIPT = (
    "import importlib.metadata, json, sys, genfacade, torch; "
    "from genfacade import config; config.load(); "
    "dist = importlib.metadata.distribution('genfacade'); "
    "direct = dist.read_text('direct_url.json') or ''; "
    "editable = '\"editable\": true' in direct or '\"editable\":true' in direct; "
    "print(json.dumps({'prefix': sys.prefix, 'base_prefix': sys.base_prefix, "
    "'genfacade_file': genfacade.__file__, 'genfacade_version': dist.version, "
    "'config_ok': True, 'torch_version': torch.__version__, "
    "'cuda_available': bool(torch.cuda.is_available()), "
    "'editable': editable, 'sys_path': list(sys.path)}))"
)


class State(StrEnum):
    INIT = "init"
    CHECKING = "checking"
    INSTALLING = "installing"
    RUNNING = "running"
    VERIFIED = "verified"
    FAILED = "failed"
    TIMED_OUT = "timed_out"


class Reason(StrEnum):
    ARCHIVE_MANIFEST_INVALID = "archive_manifest_invalid"
    ARCHIVE_SOURCE_INVALID = "archive_source_invalid"
    ARCHIVE_WHEEL_INVALID = "archive_wheel_invalid"
    ARCHIVE_RELEASE_INVALID = "archive_release_invalid"
    ARCHIVE_VAL_INVALID = "archive_val_invalid"
    ARCHIVE_ISOLATION_INVALID = "archive_isolation_invalid"
    ARCHIVE_RUN_FAILED = "archive_run_failed"
    ARCHIVE_TIMEOUT = "archive_timeout"
    ARCHIVE_IO_ERROR = "archive_io_error"


class Step1Kind(StrEnum):
    STUB = "stub"


class DeviceKind(StrEnum):
    CPU = "cpu"


class RunMode(StrEnum):
    WITH_OPENINGS = "with_openings"


class ValSplit(StrEnum):
    VAL = "val"


class ValSource(StrEnum):
    SYNTHETIC = "synthetic"


TRANSITIONS: dict[State, frozenset[State]] = {
    State.INIT: frozenset({State.CHECKING, State.FAILED, State.TIMED_OUT}),
    State.CHECKING: frozenset({State.INSTALLING, State.FAILED, State.TIMED_OUT}),
    State.INSTALLING: frozenset({State.RUNNING, State.FAILED, State.TIMED_OUT}),
    State.RUNNING: frozenset({State.VERIFIED, State.FAILED, State.TIMED_OUT}),
    State.VERIFIED: frozenset(),
    State.FAILED: frozenset(),
    State.TIMED_OUT: frozenset(),
}


class ArchiveError(Exception):
    def __init__(self, reason: Reason, detail: str = "") -> None:
        super().__init__(detail or reason.value)
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class Case:
    id: str
    seed: int
    path: str
    sha256: str
    text: str
    mode: RunMode


@dataclass(frozen=True)
class Manifest:
    archive: str
    commit_sha: str
    tree_sha: str
    source_paths: tuple[str, ...]
    source_sha256: str
    source_epoch: int
    wheel: str
    wheel_sha256: str
    dependencies: dict[str, str]
    resources_sha256: dict[str, str]
    release_assets: dict[str, str]
    adapter_files: dict[str, str]
    step1: Step1Kind
    step4: str
    device: DeviceKind
    layout_seed: int
    threads: int
    timeout_s: dict[str, int]
    cases: tuple[Case, ...]
    val_sha256: str
    expected: dict[str, dict[str, str]]
    run_argv: tuple[str, ...]
    reproduce: str


@dataclass(frozen=True)
class PackPaths:
    repo: Path
    release_dir: Path
    wheelhouse: Path
    bundle: Path


@dataclass(frozen=True)
class VerifyPaths:
    bundle: Path
    out: Path
    manifest_sha256: str


@dataclass(frozen=True)
class CaseResult:
    id: str
    argv: list[str]
    exit_code: int | None
    elapsed_s: float
    step1_model: str | None
    layout_model: str | None
    attempts: list[dict[str, object]] | None
    outputs: dict[str, dict[str, str | None]]
    reason: Reason | None


@dataclass
class Report:
    path: Path
    data: dict[str, object]
    state: State = State.INIT
    reason: Reason | None = None


def _bytes_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _require(ok: bool, reason: Reason, detail: str) -> None:
    if not ok:
        raise ArchiveError(reason, detail)


def _is_hex64(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(ch in HEX_CHARS for ch in value)


def _is_safe_rel(value: object) -> bool:
    ok = isinstance(value, str) and bool(value) and not value.startswith("/")
    return ok and not any(p in ("", ".", "..") for p in value.split("/"))


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_hex_map(raw: object, *, names_are_paths: bool = False) -> dict[str, str]:
    _require(isinstance(raw, dict) and bool(raw), Reason.ARCHIVE_MANIFEST_INVALID, "empty map")
    result: dict[str, str] = {}
    for key, val in raw.items():
        valid_entry = isinstance(key, str) and _is_hex64(val)
        _require(valid_entry, Reason.ARCHIVE_MANIFEST_INVALID, f"invalid hash entry: {key!r}")
        _require(
            not names_are_paths or _is_safe_rel(key),
            Reason.ARCHIVE_MANIFEST_INVALID,
            f"unsafe path: {key!r}",
        )
        result[key] = val
    return result


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data: dict[str, object] = {}
    for key, val in pairs:
        _require(key not in data, Reason.ARCHIVE_MANIFEST_INVALID, f"duplicate key: {key}")
        data[key] = val
    return data


def _parse_enum[T: StrEnum](enum_cls: type[T], value: object) -> T:
    _require(isinstance(value, str), Reason.ARCHIVE_MANIFEST_INVALID, enum_cls.__name__)
    try:
        return enum_cls(value)
    except ValueError as exc:
        raise ArchiveError(Reason.ARCHIVE_MANIFEST_INVALID, str(exc)) from exc


def _parse_case(item: object) -> Case:
    _require(isinstance(item, dict), Reason.ARCHIVE_MANIFEST_INVALID, "case must be object")
    cid, seed, path = item.get("id"), item.get("seed"), item.get("path")
    digest, text = item.get("sha256"), item.get("text")
    mode = _parse_enum(RunMode, item.get("mode"))
    ok = (
        _is_safe_rel(path) and _is_hex64(digest) and _is_int(seed)
        and mode is RunMode.WITH_OPENINGS and isinstance(cid, str) and isinstance(text, str)
    )
    _require(ok, Reason.ARCHIVE_MANIFEST_INVALID, "invalid case fields")
    return Case(cid, seed, path, digest, text, mode)


def _validate_cases(val: dict[str, object]) -> tuple[Case, ...]:
    split = _parse_enum(ValSplit, val.get("split"))
    source = _parse_enum(ValSource, val.get("source"))
    raw_cases = val.get("cases")
    ok_head = (
        split is ValSplit.VAL and source is ValSource.SYNTHETIC
        and isinstance(raw_cases, list) and len(raw_cases) == len(EXPECTED_CASE_IDS)
    )
    _require(ok_head, Reason.ARCHIVE_MANIFEST_INVALID, "unexpected val section")
    canon = json.dumps(raw_cases, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    _require(_bytes_sha256(canon.encode("utf-8")) == val.get("sha256"),
             Reason.ARCHIVE_MANIFEST_INVALID, "val sha256 mismatch")
    cases = tuple(_parse_case(item) for item in raw_cases)
    _require(tuple(c.id for c in cases) == EXPECTED_CASE_IDS,
             Reason.ARCHIVE_MANIFEST_INVALID, "unexpected case ids")
    return cases


def _validate_expected(raw: object) -> dict[str, dict[str, str]]:
    ok_keys = isinstance(raw, dict) and set(raw) == set(EXPECTED_CASE_IDS)
    _require(ok_keys, Reason.ARCHIVE_MANIFEST_INVALID, "invalid expected case keys")
    result: dict[str, dict[str, str]] = {}
    for cid, files in raw.items():
        ok_files = isinstance(files, dict) and set(files) == set(EXPECTED_OUTPUTS)
        _require(ok_files, Reason.ARCHIVE_MANIFEST_INVALID, f"invalid expected outputs: {cid}")
        result[cid] = _check_hex_map(files)
    return result


def _validate_header(raw: dict[str, object]) -> tuple[Step1Kind, DeviceKind, dict[str, str]]:
    ver = raw.get("schema_version")
    ok_head = (
        _is_int(ver) and ver == 1 and raw.get("archive") == ARCHIVE_NAME
        and raw.get("commit_sha") == BASE_COMMIT and raw.get("tree_sha") == BASE_TREE
    )
    _require(ok_head, Reason.ARCHIVE_MANIFEST_INVALID, "invalid manifest header")
    src, rel, prof = raw["source"], raw["release"], raw["profile"]
    _require(_is_hex64(src.get("sha256")) and _is_int(src.get("epoch")),
             Reason.ARCHIVE_MANIFEST_INVALID, "invalid source section")
    step1 = _parse_enum(Step1Kind, prof.get("step1"))
    device = _parse_enum(DeviceKind, prof.get("device"))
    _require(step1 is Step1Kind.STUB and device is DeviceKind.CPU,
             Reason.ARCHIVE_MANIFEST_INVALID, "unsupported profile")
    assets = _check_hex_map(rel.get("assets"))
    _require(set(assets) == set(EXPECTED_ASSETS),
             Reason.ARCHIVE_MANIFEST_INVALID, "unexpected release assets")
    return step1, device, assets


def validate_manifest(raw: dict[str, object]) -> Manifest:
    step1, device, assets = _validate_header(raw)
    src, rel, prof, val = raw["source"], raw["release"], raw["profile"], raw["val"]
    return Manifest(
        archive=str(raw["archive"]), commit_sha=str(raw["commit_sha"]),
        tree_sha=str(raw["tree_sha"]), source_paths=tuple(str(p) for p in src["paths"]),
        source_sha256=str(src["sha256"]), source_epoch=int(src["epoch"]),
        wheel=str(raw["wheel"]), wheel_sha256=str(raw["wheel_sha256"]),
        dependencies=_check_hex_map(raw["dependencies"], names_are_paths=True),
        resources_sha256=_check_hex_map(raw["resources_sha256"]), release_assets=assets,
        adapter_files=_check_hex_map(rel.get("adapter_files"), names_are_paths=True),
        step1=step1, step4=str(prof["step4"]), device=device,
        layout_seed=int(prof["layout_seed"]), threads=int(prof["threads"]),
        timeout_s={str(k): int(v) for k, v in prof["timeout_s"].items()},
        cases=_validate_cases(val), val_sha256=str(val["sha256"]),
        expected=_validate_expected(raw["expected"]),
        run_argv=tuple(str(arg) for arg in raw["run_argv"]), reproduce=str(raw["reproduce"]),
    )


def read_manifest(path: Path, expected: str) -> Manifest:
    _require(_is_hex64(expected), Reason.ARCHIVE_MANIFEST_INVALID, "invalid expected sha256")
    raw_bytes = path.read_bytes()
    _require(_bytes_sha256(raw_bytes) == expected,
             Reason.ARCHIVE_MANIFEST_INVALID, "manifest digest mismatch")
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"), object_pairs_hook=_no_duplicates)
        _require(isinstance(parsed, dict), Reason.ARCHIVE_MANIFEST_INVALID, "root must be object")
        return validate_manifest(parsed)
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as exc:
        raise ArchiveError(Reason.ARCHIVE_MANIFEST_INVALID, str(exc)) from exc


def check_source_tar(tar_path: Path, manifest: Manifest) -> None:
    _require(tar_path.is_file() and sha256(tar_path) == manifest.source_sha256,
             Reason.ARCHIVE_SOURCE_INVALID, "source.tar digest mismatch")


def _tar_py_files(tar_path: Path) -> dict[str, bytes]:
    with tarfile.open(tar_path, "r") as tar:
        return {
            m.name: tar.extractfile(m).read()  # type: ignore[union-attr]
            for m in tar.getmembers()
            if m.isfile() and m.name.endswith(".py")
        }


def _resource_digest(zf: zipfile.ZipFile, prefix: str) -> str:
    head = prefix.rstrip("/") + "/"
    lines = [
        f"{_bytes_sha256(zf.read(name))}  {name}\n"
        for name in sorted(zf.namelist())
        if name.startswith(head) and not name.endswith("/") and not name.endswith(".py")
    ]
    return _bytes_sha256("".join(lines).encode("utf-8"))


def _verify_main_wheel(wheel_path: Path, source_tar: Path, manifest: Manifest) -> str:
    expected_py = _tar_py_files(source_tar)
    with zipfile.ZipFile(wheel_path, "r") as zf:
        wheel_py = {n: zf.read(n) for n in zf.namelist() if n.endswith(".py")}
        _require(wheel_py == expected_py, Reason.ARCHIVE_WHEEL_INVALID, "python content mismatch")
        meta = zf.read("genfacade-0.0.1.dist-info/METADATA").decode("utf-8")
        _require("Name: genfacade" in meta and "Version: 0.0.1" in meta,
                 Reason.ARCHIVE_WHEEL_INVALID, "wheel metadata mismatch")
        for prefix, expected_hash in manifest.resources_sha256.items():
            _require(_resource_digest(zf, prefix) == expected_hash,
                     Reason.ARCHIVE_WHEEL_INVALID, f"resource mismatch: {prefix}")
    return sha256(wheel_path)


def check_wheels(wheelhouse: Path, source_tar: Path, manifest: Manifest) -> dict[str, str]:
    found = {p.name: p for p in wheelhouse.iterdir() if p.is_file() and p.suffix == ".whl"}
    _require(set(found) == {manifest.wheel, *manifest.dependencies},
             Reason.ARCHIVE_WHEEL_INVALID, "wheel set mismatch")
    for name, expected_hash in manifest.dependencies.items():
        _require(sha256(found[name]) == expected_hash,
                 Reason.ARCHIVE_WHEEL_INVALID, f"dependency hash mismatch: {name}")
    main_sha = _verify_main_wheel(found[manifest.wheel], source_tar, manifest)
    return {"wheel_sha256": main_sha, **manifest.dependencies}


def _check_sums_text(sums_bytes: bytes, manifest: Manifest) -> None:
    parsed: dict[str, str] = {}
    for line in sums_bytes.decode("utf-8").splitlines():
        digest, name = line.split("  ", 1)
        ok_entry = name not in parsed and digest == manifest.release_assets.get(name)
        _require(ok_entry, Reason.ARCHIVE_RELEASE_INVALID, f"bad sum entry: {name}")
        parsed[name] = digest
    expected_keys = set(manifest.release_assets) - {"SHA256SUMS.txt"}
    _require(set(parsed) == expected_keys, Reason.ARCHIVE_RELEASE_INVALID, "SHA256SUMS mismatch")


def check_release(folder: Path, manifest: Manifest) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for name, expected_hash in manifest.release_assets.items():
        target = folder / name
        _require(target.is_file() and sha256(target) == expected_hash,
                 Reason.ARCHIVE_RELEASE_INVALID, f"asset mismatch: {name}")
        hashes[name] = expected_hash
    _check_sums_text((folder / "SHA256SUMS.txt").read_bytes(), manifest)
    return hashes


def _safe_adapter_members(tar: tarfile.TarFile, expected: set[str]) -> dict[str, tarfile.TarInfo]:
    members: dict[str, tarfile.TarInfo] = {}
    root_name = TAR_ADAPTER_PREFIX.rstrip("/")
    for info in [m for m in tar.getmembers() if not (m.name == root_name and m.isdir())]:
        ok_type = info.isfile() and info.name.startswith(TAR_ADAPTER_PREFIX)
        _require(ok_type, Reason.ARCHIVE_RELEASE_INVALID, f"unsafe member: {info.name}")
        key = ADAPTER_PREFIX + info.name.removeprefix(TAR_ADAPTER_PREFIX)
        _require(key in expected and key not in members,
                 Reason.ARCHIVE_RELEASE_INVALID, f"unexpected member: {info.name}")
        members[key] = info
    _require(set(members) == expected, Reason.ARCHIVE_RELEASE_INVALID, "incomplete adapter archive")
    return members


def restore_models(release_dir: Path, work: Path, manifest: Manifest) -> dict[str, str]:
    restored: dict[str, str] = {}
    layout_dir = work / "data" / "models" / "layout"
    layout_dir.mkdir(parents=True, exist_ok=True)
    pairs = (("layout-model.pt", "model.pt"), ("layout-model.json", "model.json"))
    for src_name, dst_name in pairs:
        dst = layout_dir / dst_name
        shutil.copyfile(release_dir / src_name, dst)
        restored[f"data/models/layout/{dst_name}"] = sha256(dst)
    with tarfile.open(release_dir / "step1-lora-v3.tar.gz", "r:gz") as tar:
        members = _safe_adapter_members(tar, set(manifest.adapter_files))
        for rel_key, info in members.items():
            stream = tar.extractfile(info)
            data = stream.read() if stream is not None else b""
            _require(_bytes_sha256(data) == manifest.adapter_files[rel_key],
                     Reason.ARCHIVE_RELEASE_INVALID, f"adapter mismatch: {rel_key}")
            dst = work / rel_key
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            restored[rel_key] = _bytes_sha256(data)
    return restored


def check_val(folder: Path, manifest: Manifest) -> dict[str, str]:
    result: dict[str, str] = {}
    for case in manifest.cases:
        target = folder / Path(case.path).name
        _require(target.is_file() and sha256(target) == case.sha256,
                 Reason.ARCHIVE_VAL_INVALID, f"val mismatch: {case.id}")
        result[case.id] = case.sha256
    return result


def check_platform() -> dict[str, str]:
    system_name, machine = platform.system(), platform.machine()
    ok = system_name == "Linux" and machine == "x86_64" and sys.version_info[:2] == (3, 12)
    _require(ok, Reason.ARCHIVE_ISOLATION_INVALID, "unsupported platform")
    return {"system": system_name, "machine": machine, "python": platform.python_version()}


def clean_env(venv: Path, home: Path, manifest: Manifest) -> dict[str, str]:
    threads = str(manifest.threads)
    return {
        "PATH": str(venv / "bin"), "HOME": str(home), "LANG": "C.UTF-8",
        "PYTHONNOUSERSITE": "1", "PYTHONSAFEPATH": "1", "PYTHONHASHSEED": "0",
        "CUDA_VISIBLE_DEVICES": "", "OMP_NUM_THREADS": threads, "MKL_NUM_THREADS": threads,
        "OPENBLAS_NUM_THREADS": threads, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
        "GENFACADE_STEP1_ADAPTER": "",
    }


def _inside_git(path: Path) -> bool:
    resolved = path.resolve()
    return any((parent / ".git").exists() for parent in (resolved, *resolved.parents))


def _run_checked(
    cmd: list[str], cwd: Path | None, env: dict[str, str] | None, timeout: int
) -> subprocess.CompletedProcess[str]:
    try:
        done = subprocess.run(  # noqa: S603 — фиксированный список аргументов без shell
            cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False, timeout=timeout
        )
    except subprocess.TimeoutExpired as exc:
        raise ArchiveError(Reason.ARCHIVE_TIMEOUT, str(cmd)) from exc
    _require(done.returncode == 0, Reason.ARCHIVE_ISOLATION_INVALID, done.stderr or done.stdout)
    return done


def _validate_probe(info: dict[str, object], venv: Path) -> None:
    in_venv = Path(str(info.get("genfacade_file", ""))).is_relative_to(venv)
    ok = (
        info.get("prefix") != info.get("base_prefix")
        and info.get("editable") is False
        and info.get("config_ok") is True
        and info.get("cuda_available") is False
        and in_venv
        and "+cpu" in str(info.get("torch_version", ""))
    )
    _require(ok, Reason.ARCHIVE_ISOLATION_INVALID, "venv probe rejected")


def install(bundle: Path, work: Path, manifest: Manifest) -> tuple[Path, dict[str, object]]:
    venv, venv_py, wh_dir = work / "venv", work / "venv" / "bin" / "python", bundle.resolve() / "wh"
    wheels = sorted(str(wh_dir / n) for n in (manifest.wheel, *manifest.dependencies))
    timeout = manifest.timeout_s["install"]
    _run_checked([sys.executable, "-I", "-m", "venv", str(venv)], work, None, timeout)
    pip_install = [
        str(venv_py), "-I", "-m", "pip", "--isolated", "install",
        "--disable-pip-version-check", "--no-index", "--no-cache-dir",
        "--no-compile", "--no-deps", *wheels,
    ]
    _run_checked(pip_install, work, None, timeout)
    _run_checked([str(venv_py), "-I", "-m", "pip", "check"], work, None, timeout)
    probe = _run_checked([str(venv_py), "-I", "-c", _PROBE_SCRIPT], work, None, timeout)
    info = json.loads(probe.stdout)
    _validate_probe(info, venv)
    return venv, info


def _build_case_argv(venv: Path, case: Case, out_dir: Path, manifest: Manifest) -> list[str]:
    repl = {"{path}": case.path, "{text}": case.text, "{mode}": case.mode.value,
            "{out}": str(out_dir)}
    argv = [repl.get(tok, tok) for tok in manifest.run_argv]
    argv[0] = str(venv / "bin" / "genfacade")
    return argv


def _check_outputs(
    out_dir: Path, case: Case, manifest: Manifest
) -> tuple[dict[str, dict[str, str | None]], bool]:
    outputs: dict[str, dict[str, str | None]] = {}
    ok = True
    for name, exp_hash in manifest.expected[case.id].items():
        path = out_dir / name
        act_hash = sha256(path) if path.is_file() else None
        outputs[name] = {"expected": exp_hash, "actual": act_hash}
        ok = ok and act_hash == exp_hash
    return outputs, ok


def _check_meta(
    out_dir: Path, manifest: Manifest
) -> tuple[str | None, str | None, list | None, bool]:
    meta_path = out_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    layout = meta.get("layout") or {}
    attempts = layout.get("attempts")
    s1, lm = meta.get("step1_model"), layout.get("model")
    first_ok = (
        isinstance(attempts, list) and bool(attempts)
        and attempts[0].get("seed") == manifest.layout_seed
        and attempts[0].get("error") is None
    )
    ok = (
        meta.get("refusal") is None and s1 == manifest.step1.value
        and meta.get("step1_fallback") is False and lm == manifest.step4
        and meta.get("errors") == 0 and first_ok
    )
    return s1, lm, attempts, ok


def run_case(venv: Path, work: Path, case: Case, manifest: Manifest) -> CaseResult:
    out_dir, home = work / "runs" / case.id, work / "home"
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    home.mkdir(parents=True, exist_ok=True)
    argv = _build_case_argv(venv, case, out_dir, manifest)
    t0 = time.monotonic()
    try:
        done = subprocess.run(  # noqa: S603 — проверенный argv без shell
            argv, cwd=work, env=clean_env(venv, home, manifest), capture_output=True,
            text=True, check=False, timeout=manifest.timeout_s["run"],
        )
    except subprocess.TimeoutExpired:
        return CaseResult(case.id, argv, None, time.monotonic() - t0, None, None, None, {},
                          Reason.ARCHIVE_TIMEOUT)
    except OSError:
        return CaseResult(case.id, argv, None, time.monotonic() - t0, None, None, None, {},
                          Reason.ARCHIVE_IO_ERROR)
    outputs, out_ok = _check_outputs(out_dir, case, manifest)
    s1, lm, attempts, meta_ok = _check_meta(out_dir, manifest)
    reason = None if (done.returncode == 0 and meta_ok and out_ok) else Reason.ARCHIVE_RUN_FAILED
    return CaseResult(case.id, argv, done.returncode, time.monotonic() - t0, s1, lm, attempts,
                      outputs, reason)


def transition(report: Report, target: State, reason: Reason | None = None) -> None:
    if target not in TRANSITIONS[report.state]:
        raise ValueError(f"invalid transition: {report.state.value} -> {target.value}")
    payload = {**report.data, "state": target.value,
               "reason": None if reason is None else reason.value}
    report.path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=report.path.parent, suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(tmp_path, report.path)
    except OSError as exc:
        tmp_path.unlink(missing_ok=True)
        raise ArchiveError(Reason.ARCHIVE_IO_ERROR, str(exc)) from exc
    report.state, report.reason = target, reason


def _export_source(paths: PackPaths, tar_path: Path, manifest: Manifest) -> None:
    repo = str(paths.repo)
    git_bin = shutil.which("git") or "git"
    commit = _run_checked([git_bin, "-C", repo, "rev-parse", f"{BASE_COMMIT}^{{commit}}"],
                          None, None, 60).stdout.strip()
    tree = _run_checked([git_bin, "-C", repo, "rev-parse", f"{BASE_COMMIT}^{{tree}}"],
                        None, None, 60).stdout.strip()
    _require(commit == manifest.commit_sha and tree == manifest.tree_sha,
             Reason.ARCHIVE_SOURCE_INVALID, "git revision mismatch")
    _run_checked([git_bin, "-C", repo, "archive", "--format=tar", "-o", str(tar_path),
                  BASE_COMMIT, *manifest.source_paths], None, None, 120)
    raw = subprocess.run(  # noqa: S603 — фиксированная команда git
        [git_bin, "get-tar-commit-id"], input=tar_path.read_bytes(),
        capture_output=True, check=False,
    ).stdout
    tid = (raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)).strip()
    _require(tid == manifest.commit_sha, Reason.ARCHIVE_SOURCE_INVALID, "tar commit id mismatch")
    check_source_tar(tar_path, manifest)


def _build_wheel(tar_path: Path, wh_dir: Path, manifest: Manifest) -> None:
    with tempfile.TemporaryDirectory() as build_root:
        build_dir = Path(build_root)
        with tarfile.open(tar_path, "r") as tar:
            tar.extractall(build_dir, filter="data")
        env = {"PATH": os.environ.get("PATH", ""), "SOURCE_DATE_EPOCH": str(manifest.source_epoch)}
        cmd = [sys.executable, "-m", "pip", "wheel", "--no-build-isolation", "--no-deps",
               "--no-cache-dir", "-w", str(wh_dir), "."]
        _run_checked(cmd, build_dir, env, manifest.timeout_s["build"])


def pack(paths: PackPaths) -> None:
    _require(not paths.bundle.exists(), Reason.ARCHIVE_IO_ERROR, f"bundle exists: {paths.bundle}")
    manifest_src = SCRIPT_DIR / MANIFEST_FILENAME
    manifest = read_manifest(manifest_src, MANIFEST_SHA256)
    paths.bundle.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=paths.bundle.parent, prefix=".pack-") as tmp_root:
        stage = Path(tmp_root) / "bundle"
        for sub in ("wh", "release", "val"):
            (stage / sub).mkdir(parents=True)
        _export_source(paths, stage / "source.tar", manifest)
        for name in manifest.dependencies:
            shutil.copyfile(paths.wheelhouse / name, stage / "wh" / name)
        _build_wheel(stage / "source.tar", stage / "wh", manifest)
        check_wheels(stage / "wh", stage / "source.tar", manifest)
        for name in manifest.release_assets:
            shutil.copyfile(paths.release_dir / name, stage / "release" / name)
        check_release(stage / "release", manifest)
        for case in manifest.cases:
            fname = Path(case.path).name
            shutil.copyfile(SCRIPT_DIR / VAL_DIRNAME / fname, stage / "val" / fname)
        check_val(stage / "val", manifest)
        shutil.copyfile(manifest_src, stage / MANIFEST_FILENAME)
        shutil.copyfile(SCRIPT_DIR / "archive_v1_legacy.py", stage / "archive_v1_legacy.py")
        os.replace(stage, paths.bundle)


def _record_result(res: CaseResult) -> dict[str, object]:
    return {
        "id": res.id, "argv": res.argv, "exit_code": res.exit_code,
        "elapsed_s": round(res.elapsed_s, 3), "step1_model": res.step1_model,
        "layout_model": res.layout_model, "attempts": res.attempts,
        "outputs": res.outputs, "reason": None if res.reason is None else res.reason.value,
    }


def _run_verify_steps(
    report: Report, paths: VerifyPaths, manifest: Manifest, work: Path
) -> tuple[int, list[CaseResult]]:
    transition(report, State.CHECKING)
    _require(not _inside_git(paths.out), Reason.ARCHIVE_ISOLATION_INVALID, "out inside git")
    check_platform()
    check_source_tar(paths.bundle / "source.tar", manifest)
    wheel_info = check_wheels(paths.bundle / "wh", paths.bundle / "source.tar", manifest)
    rel_info = check_release(paths.bundle / "release", manifest)
    check_val(paths.bundle / "val", manifest)
    transition(report, State.INSTALLING)
    venv, isolation = install(paths.bundle, work, manifest)
    installed = restore_models(paths.bundle / "release", work, manifest)
    val_dir = work / "val"
    val_dir.mkdir(parents=True, exist_ok=True)
    for case in manifest.cases:
        fname = Path(case.path).name
        shutil.copyfile(paths.bundle / "val" / fname, val_dir / fname)
    check_val(val_dir, manifest)
    report.data.update({
        "wheel_sha256": wheel_info["wheel_sha256"], "release_hashes": rel_info,
        "installed_model_hashes": installed, "isolation": isolation,
    })
    transition(report, State.RUNNING)
    results = [run_case(venv, work, case, manifest) for case in manifest.cases]
    runs_dir = work / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(runs_dir, paths.out / "runs", dirs_exist_ok=True)
    return sum(1 for r in results if r.reason is None), results


def verify_clean_venv(paths: VerifyPaths) -> int:
    report = Report(path=paths.out / "protocol.json", data={"schema_version": 1})
    try:
        manifest = read_manifest(paths.bundle / MANIFEST_FILENAME, paths.manifest_sha256)
        report.data.update({
            "archive": manifest.archive, "commit_sha": manifest.commit_sha,
            "manifest_sha256": paths.manifest_sha256,
            "script_sha256": sha256(Path(__file__).resolve()),
            "source_sha256": manifest.source_sha256, "val_sha256": manifest.val_sha256,
            "expected_count": len(manifest.cases), "passed_count": 0, "cases": [],
        })
        with tempfile.TemporaryDirectory(prefix="gf864-verify-") as tmp_root:
            passed, results = _run_verify_steps(report, paths, manifest, Path(tmp_root))
        report.data["passed_count"] = passed
        report.data["cases"] = [_record_result(r) for r in results]
        target = State.VERIFIED if passed == len(manifest.cases) else State.FAILED
        fail_reason = None if target is State.VERIFIED else next(
            r.reason for r in results if r.reason is not None
        )
        transition(report, target, fail_reason)
        return 0 if target is State.VERIFIED else 1
    except ArchiveError as exc:
        target = State.TIMED_OUT if exc.reason is Reason.ARCHIVE_TIMEOUT else State.FAILED
        if report.state in TRANSITIONS and target in TRANSITIONS[report.state]:
            transition(report, target, exc.reason)
        return 1


def selftest() -> int:
    manifest = read_manifest(SCRIPT_DIR / MANIFEST_FILENAME, MANIFEST_SHA256)
    with tempfile.TemporaryDirectory() as tmp_root:
        tmp = Path(tmp_root)
        bundle, out = tmp / "empty", tmp / "out"
        bundle.mkdir()
        bad = json.dumps({"schema_version": 1, "archive": ARCHIVE_NAME,
                          "commit_sha": BASE_COMMIT, "tree_sha": BASE_TREE}).encode("utf-8")
        (bundle / MANIFEST_FILENAME).write_bytes(bad)
        rc = verify_clean_venv(VerifyPaths(bundle, out, _bytes_sha256(bad)))
    return 0 if rc == 1 and len(manifest.cases) == len(EXPECTED_CASE_IDS) else 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Archive and verify v1.0-legacy-gpt.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--selftest", action="store_true")
    group.add_argument("--pack", action="store_true")
    group.add_argument("--verify-clean-venv", action="store_true")
    parser.add_argument("--release-dir", type=Path)
    parser.add_argument("--wheelhouse", type=Path)
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--manifest-sha256", default=MANIFEST_SHA256)
    parser.add_argument("--repo", type=Path, default=SCRIPT_DIR.parent)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    if args.selftest:
        return selftest()
    if args.pack:
        pack(PackPaths(args.repo, args.release_dir, args.wheelhouse, args.bundle))
        return 0
    return verify_clean_venv(VerifyPaths(args.bundle, args.out, args.manifest_sha256))


if __name__ == "__main__":
    sys.exit(main())

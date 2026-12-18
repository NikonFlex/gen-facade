"""Выкладка датасета (gf#391, R1–R4): одна команда собирает каталог с нашей разметкой,
скриптами сбора, конфигами синтетики, лицензией и README; запрещённые файлы ловит проверка.

CLI: `python3 tools/publish_dataset.py <out_dir>` собирает и проверяет каталог,
`python3 tools/publish_dataset.py --verify-only <out_dir>` проверяет готовый (код 0 — чистый,
код != 0 — есть запрещённое или не хватает обязательного).
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    "stroim": "строим.дом.рф",
    "freefarmhouse": "FreeFarmhouse",
    "solar-decathlon": "Solar Decathlon",
}
FORBIDDEN_NAMES = {"OBJ_MODELS", "component_labels.zip", "RESIDENTIALhouse_001", "train_split.txt"}
FORBIDDEN_SUFFIXES = {".jpg", ".jpeg", ".png", ".pdf", ".obj", ".mtl"}


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower())


def _forbidden(release: Path) -> list[str]:
    return sorted(
        path.relative_to(release).as_posix()
        for path in release.rglob("*")
        if path.name in FORBIDDEN_NAMES or path.suffix.lower() in FORBIDDEN_SUFFIXES
    )


def _assert_whitelist(release: Path) -> None:
    assert not _forbidden(release), f"в выкладке запрещённые файлы: {_forbidden(release)}"
    for source in SOURCES:
        origin, copy = ROOT / "markup" / source, release / "markup" / source
        expected = {path.name for path in origin.glob("*.toml")} | {"LICENSE.md"}
        assert {path.name for path in copy.iterdir()} == expected, source
        for name in expected:
            assert (copy / name).read_bytes() == (origin / name).read_bytes(), f"{source}/{name}"
    assert not (release / "markup" / "stroim" / "BRIEF.md").exists()
    assert not (release / "markup" / "stroim" / "check.json").exists()

    for name in ("fetch_stroim.py", "fetch_solar_decathlon.py"):
        assert (release / "scripts" / name).read_bytes() == (ROOT / "tools" / name).read_bytes()
    for name in ("synthetic.toml", "data.toml"):
        assert (release / "synthetic" / name).read_bytes() == (
            ROOT / "genfacade" / "config" / name).read_bytes()
    assert (release / "synthetic" / "generate_synthetic.sh").is_file()
    assert (release / "splits" / "manual_manifest.json").read_bytes() == (
        ROOT / "splits" / "manual_manifest.json").read_bytes()


def _assert_conditions(text: str, where: str) -> None:
    """Условия всех источников — с различиями: FreeFarmhouse CC BY-SA 4.0, строим.дом.рф п. 5.3,
    Solar Decathlon PD и учебные без штампа, BuildingNet не перераспространяется; условия на
    синтетику и код генератора отделены и ждут утверждения владельцем."""
    low = _flat(text)
    for phrase in ("cc by-sa 4.0", "5.3", "buildingnet", "sd-ny-2011.toml",
                   "синтет", "утвержд", "владел"):
        assert phrase in low, f"{where}: нет {phrase!r}"
    assert "общественное достояние" in low or "public domain" in low, where
    for name in ("freefarmhouse", "строим.дом.рф", "solar decathlon"):
        assert name in low, f"{where}: нет источника {name!r}"
    assert "код" in low and "генератор" in low, where


def _assert_docs(release: Path) -> None:
    readme = (release / "README.md").read_text()
    license_text = (release / "LICENSE.md").read_text()
    _assert_conditions(readme, "README.md")
    _assert_conditions(license_text, "LICENSE.md")

    flat = _flat(readme)
    for source, title in SOURCES.items():
        count = len(list((ROOT / "markup" / source).glob("*.toml")))
        pattern = (rf"{re.escape(title.lower())}.{{0,300}}?\b{count}\b"
                   rf"|\b{count}\b.{{0,300}}?{re.escape(title.lower())}")
        assert re.search(pattern, flat), f"README: у {title} нет фактического счётчика {count}"
    for phrase in ("git clone", "pip install -e .", "pillow", "pymupdf",
                   "fetch_stroim.py", "fetch_solar_decathlon.py",
                   "genfacade -c synthetic manual", "genfacade -c synthetic synth"):
        assert phrase in flat, f"README: нет шага сборки {phrase!r}"
    assert re.search(r"git checkout|git rev-parse|ревизи|commit", flat), "README: нет ревизии"
    assert re.search(r"freefarmhouse.{0,200}pdf|pdf.{0,200}freefarmhouse", flat)


def _run_generated(script: Path, release: Path, tmp_path: Path) -> None:
    syntax = subprocess.run(["sh", "-n", str(script)], capture_output=True, text=True,  # noqa: S603, S607
                            check=False)
    assert syntax.returncode == 0, syntax.stderr

    log = tmp_path / "genfacade.args"
    fake = tmp_path / "bin" / "genfacade"
    fake.parent.mkdir()
    fake.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$GENFACADE_LOG\"\n")
    fake.chmod(0o755)
    env = {**os.environ, "GENFACADE_LOG": str(log),
           "PATH": str(fake.parent) + os.pathsep + os.environ.get("PATH", "")}
    done = subprocess.run(["sh", str(script)], cwd=release, env=env,  # noqa: S603, S607
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    calls = [line.split() for line in log.read_text().splitlines() if line.strip()]
    assert calls, "generate_synthetic.sh не позвал genfacade из PATH"
    marker = ["-c", "synthetic", "synth", "-n"]
    match = next((i for i in range(len(calls[0])) if calls[0][i:i + len(marker)] == marker), None)
    assert match is not None, calls
    count = calls[0][match + len(marker)]
    assert count.isdigit() and int(count) > 0, calls


def _verify_ok(publish, release: Path) -> bool:
    try:
        result = publish.verify_release(release)
    except (Exception, SystemExit):
        return False
    if result is None or result is True:
        return True
    if result is False:
        return False
    return not bool(result)


def _refused(action) -> bool:
    try:
        action()
    except (Exception, SystemExit):
        return True
    return False


def _cli(*args) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    return subprocess.run(  # noqa: S603
        [sys.executable, str(ROOT / "tools" / "publish_dataset.py"), *map(str, args)],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False,
    )


@pytest.mark.slow
def test_publish_dataset_end_to_end(tmp_path):
    from tools import publish_dataset

    release = tmp_path / "release"
    publish_dataset.build_release(release, ROOT)
    _assert_whitelist(release)
    _assert_docs(release)
    assert _verify_ok(publish_dataset, release)
    _run_generated(release / "synthetic" / "generate_synthetic.sh", release, tmp_path)

    # CLI собирает каталог одной командой (с автопроверкой) и проверяет готовый.
    cli_release = tmp_path / "cli-release"
    built = _cli(cli_release)
    assert built.returncode == 0, built.stderr
    assert (cli_release / "README.md").is_file()
    assert _verify_ok(publish_dataset, cli_release)
    checked = _cli("--verify-only", release)
    assert checked.returncode == 0, checked.stdout + checked.stderr

    # Непустой каталог и каталог внутри входного дерева — отказ без удаления чужого.
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    sentinel = occupied / "keep.txt"
    sentinel.write_text("keep")
    assert _refused(lambda: publish_dataset.build_release(occupied, ROOT))
    assert sentinel.read_text() == "keep"
    assert sorted(path.name for path in occupied.iterdir()) == ["keep.txt"]

    probe = Path(tempfile.mkdtemp(prefix=".publish-probe-", dir=ROOT / "markup"))
    try:
        assert _refused(lambda: publish_dataset.build_release(probe, ROOT))
        assert not list(probe.iterdir())
    finally:
        shutil.rmtree(probe, ignore_errors=True)

    # Подложенный запрещённый файл ломает проверку и функцию, и CLI.
    cases = [
        ("data/stroim/12345/facade0.jpg", False),
        ("docs/facade.png", False),
        ("docs/sheet.pdf", False),
        ("component_labels.zip", False),
        ("OBJ_MODELS", True),
        ("mesh.obj", False),
        ("mesh.mtl", False),
        ("RESIDENTIALhouse_001", False),
        ("train_split.txt", False),
    ]
    for index, (relative, is_dir) in enumerate(cases):
        bad = tmp_path / f"bad-{index}"
        shutil.copytree(release, bad)
        target = bad / relative
        if is_dir:
            target.mkdir(parents=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"forbidden")
        assert not _verify_ok(publish_dataset, bad), relative
        rejected = _cli("--verify-only", bad)
        assert rejected.returncode != 0, f"{relative}: CLI принял запрещённый файл"


def test_synthetic_license_is_consistent():
    from tools import publish_dataset

    for document in (publish_dataset.README, publish_dataset.LICENSE):
        assert "CC0-1.0" in document
        assert "MIT" in document

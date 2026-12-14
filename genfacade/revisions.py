"""Публикация файлов одного прогона. Блокировкой владеет только внешняя операция."""

import fcntl
import json
import os
import shutil
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

VERSIONS = Path("versions")
HISTORY = VERSIONS / "history.json"
LEGACY_FIRST = VERSIONS / "v1.json"


@contextmanager
def locked(folder: Path, *, shared: bool = False) -> Generator[None, None, None]:
    """Дескриптор живёт от чтения исходной версии до публикации новой."""
    path = folder / ".revision.lock"
    with path.open("rb" if shared and path.exists() else "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        yield


def snapshot(version: int) -> Path:
    return VERSIONS / f"v{version:03d}.json"


def entry(prompt: str, reply: str, unsupported: list[str]) -> dict:
    return {"prompt": prompt, "reply": reply, "unsupported": unsupported,
            "timestamp": datetime.now(UTC).isoformat(timespec="seconds")}


def initial(message: dict) -> dict:
    return {"generation_id": uuid4().hex, "current": 1,
            "versions": [{"version": 1, **message}]}


def history(folder: Path) -> dict:
    path = folder / HISTORY
    if path.is_file():
        return json.loads(path.read_text())
    # Для старых прогонов GET не пишет историю и не выдаёт новый UUID при каждом чтении.
    return {"current": 1, "versions": [{"version": 1, "prompt": "", "unsupported": [],
                                        "reply": "Исходная версия дома."}]}


def advance(folder: Path, stage: Path, current: Path, change: int | dict) -> dict:
    """Перенести старую v1 при первой записи. Откат не удаляет последующие версии."""
    data = history(folder)
    if "generation_id" not in data:
        data["generation_id"] = uuid4().hex
    if not (folder / snapshot(1)).exists() and change != 1:
        legacy = folder / LEGACY_FIRST
        (stage / VERSIONS).mkdir()
        shutil.copyfile(legacy if legacy.exists() else current, stage / snapshot(1))
    if isinstance(change, int):
        data["current"] = change
    else:
        data["current"] = len(data["versions"]) + 1
        data["versions"].append({"version": data["current"], **change})
    return data


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def record(stage: Path, data: dict, sheet_json: Path) -> None:
    (stage / VERSIONS).mkdir(exist_ok=True)
    shutil.copyfile(sheet_json, stage / snapshot(data["current"]))
    write_json(stage / HISTORY, data)


@contextmanager
def staging(folder: Path, remove: set[Path]) -> Generator[Path, None, None]:
    """Рендерим рядом с целевыми файлами. До конца рендера прошлый лист не трогаем."""
    with TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)
        yield stage
        files = {p.relative_to(stage) for p in stage.rglob("*") if p.is_file()}
        _publish(folder, stage, files | remove)


def _publish(folder: Path, stage: Path, paths: set[Path]) -> None:
    """История выходит последней. При ошибке замены возвращаем прежние inode."""
    backup = stage / "backup"
    replaced: list[Path] = []
    try:
        for path in sorted(paths, key=lambda p: (p == HISTORY, p)):
            dest = folder / path
            dest.parent.mkdir(exist_ok=True)
            if dest.is_file():
                (backup / path).parent.mkdir(parents=True, exist_ok=True)
                (backup / path).hardlink_to(dest)
            if (stage / path).is_file():
                os.replace(stage / path, dest)
            else:
                dest.unlink(missing_ok=True)
            replaced.append(path)
    except OSError:
        for path in reversed(replaced):
            if (backup / path).exists():
                os.replace(backup / path, folder / path)
            else:
                (folder / path).unlink(missing_ok=True)
        raise

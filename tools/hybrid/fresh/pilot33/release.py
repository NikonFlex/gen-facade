"""Возобновляемая сборка в отдельной папке и проверка состава выпуска."""

import hashlib
import json
import platform
import shutil
from importlib.metadata import version
from multiprocessing import Pool
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import genfacade
from genfacade.datasets import store
from genfacade.revision import git_sha
from genfacade.schema import Source

from . import audit
from .generate import attempt, dumps, profile

HERE = Path(__file__).parent
FILES = ("plan.svg", "facades.svg", "house.json")


def settings(count):
    package = Path(genfacade.__file__).parent
    code = {
        str(p.relative_to(base.parent)): audit.sha(p)
        for base in (package, HERE)
        for p in base.rglob("*")
        if p.suffix in {".py", ".toml", ".css", ".html"}
    }
    return {
        "count": count,
        "first_seed": 33000,
        "last_allowed": 37999,
        "git_sha": git_sha(),
        "code": hashlib.sha256(dumps(code).encode()).hexdigest(),
        "python": platform.python_version(),
        "versions": {k: version(k) for k in ("shapely", "numpy", "torch", "pydantic")},
        "synthetic": profile().synthetic.model_dump(mode="json"),
        "window_grid": {},
        "grid_m": profile().tokens.grid_m,
    }


def resume(stage, params):
    path = stage / "settings.json"
    if path.exists():
        if path.read_text() != dumps(params):
            raise ValueError("Настройки или код изменились, нужна отдельная папка")
    else:
        if any(stage.iterdir()):
            raise ValueError("Неизвестный состав рабочей папки")
        path.write_text(dumps(params))


def house_files(name):
    return [f"synthetic/{name}.json", *(f"projects/{name}/{f}" for f in FILES)]


def restore(stage, root):
    rows, rejected, records = [], [], []
    journal = stage / "done"
    journal.mkdir(exist_ok=True)
    seed = 33000
    while (path := journal / f"{seed}.json").exists():
        row, record, hashes = json.loads(path.read_bytes())
        if row["seed"] != seed:
            raise ValueError("Нарушена последовательность")
        if record is None:
            rejected.append(row)
        else:
            if hashes != {p: audit.sha(root / p) for p in house_files(row["id"])}:
                raise ValueError("Повреждён сохранённый дом")
            rows.append(row)
            records.append(record)
        seed += 1
    return rows, rejected, records


def generate(stage, root, count, workers):
    rows, rejected, records = restore(stage, root)
    journal = stage / "done"
    seed = 33000 + len(rows) + len(rejected)
    if len(rows) == count:
        return rows, rejected, records
    with Pool(workers) as pool:
        for row, package in pool.imap(attempt, range(seed, 38000)):
            hashes = {}
            record = None
            if package is None:
                rejected.append(row)
            else:
                sample, files, record = package
                store.write(sample, root)
                if store.read(root, sample.source, sample.id) != sample:
                    raise ValueError(f"{sample.id}: изменена запись Sample")
                folder = root / "projects" / sample.id
                folder.mkdir(parents=True, exist_ok=True)
                for name, data in files.items():
                    (folder / name).write_text(data)
                hashes = {p: audit.sha(root / p) for p in house_files(sample.id)}
                rows.append(row)
                records.append(record)
                if len(rows) % 50 == 0:
                    print(len(rows), row["seed"], len(rejected), flush=True)
            partial = journal / "next.part"
            partial.write_text(dumps([row, record, hashes]))
            partial.replace(journal / f"{row['seed']}.json")
            if len(rows) == count:
                return rows, rejected, records
    raise ValueError("Исчерпан бюджет попыток")


def expected_files(rows):
    return {
        "index.html",
        "settings.json",
        "rows.json",
        "rejected.json",
        "report.json",
        "train.jsonl",
        "val.jsonl",
        "synthetic/_manifest.json",
        "synthetic/_tokens.json",
        "synthetic/_tokens.npz",
    } | {p for r in rows for p in house_files(r["id"])}


def verify(root):
    hashes = json.loads((root / "checks.json").read_bytes())
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if actual != set(hashes) | {"checks.json", "pilot.zip"}:
        raise ValueError("Неполный выпуск или посторонние файлы")
    rows = json.loads((root / "rows.json").read_bytes())
    if (
        expected_files(rows) != set(hashes)
        or len({r["id"] for r in rows}) != len(rows)
        or len(rows) != json.loads((root / "settings.json").read_bytes())["count"]
    ):
        raise ValueError("Состав не соответствует выпуску")
    with ZipFile(root / "pilot.zip") as archive:
        if sorted(archive.namelist()) != sorted([*hashes, "checks.json"]):
            raise ValueError("Состав архива изменён")
        for p in archive.namelist():
            content = (root / p).read_bytes()
            if (p in hashes and hashlib.sha256(content).hexdigest() != hashes[p]) or archive.read(
                p
            ) != content:
                raise ValueError(f"Изменён файл {p}")


def finish(root, params, rows, rejected, records):
    if len(rows) != params["count"] or sorted(r["seed"] for r in rows + rejected) != list(
        range(33000, 33000 + len(rows) + len(rejected))
    ):
        raise ValueError("Неполная последовательность")
    report = audit.summary(root, rows, rejected, records)
    for name, obj in [
        ("rows", rows),
        ("rejected", rejected),
        ("report", report),
        ("settings", params),
    ]:
        (root / f"{name}.json").write_text(dumps(obj))
    store.write_manifest(root, Source.SYNTHETIC, {"pilot": "3.3", "rejected": len(rejected)})
    shutil.copyfile(HERE / "index.html", root / "index.html")
    hashes = {p: audit.sha(root / p) for p in sorted(expected_files(rows))}
    (root / "checks.json").write_text(dumps(hashes))
    with ZipFile(root / "pilot.zip", "w", ZIP_DEFLATED) as archive:
        for p in [*hashes, "checks.json"]:
            archive.write(root / p, p)
    verify(root)
    return report


def publish(site, count=1000, workers=4):
    if site.exists():
        raise FileExistsError(site)
    if not 1 <= count <= 5000 or workers < 1:
        raise ValueError("Проверьте размер выпуска и число процессов")
    params = settings(count)
    stage = site.with_name(f".{site.name}.work")
    stage.mkdir(exist_ok=True, parents=True)
    resume(stage, params)
    root = stage / "payload"
    root.mkdir(exist_ok=True)
    report = finish(root, params, *generate(stage, root, count, workers))
    root.rename(site)
    return report

"""Приёмка одного технического комплекта студии, gf#855."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from genfacade import config
from tools.hybrid.fresh.bundle32 import digest, model_info
from tools.hybrid.fresh.format33 import measure
from tools.hybrid.fresh.pilot33.check import require
from tools.hybrid.fresh.rich33 import labels, language, project


def write(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def inventory(root):
    return {
        str(p.relative_to(root)): digest(p.read_bytes())
        for p in sorted(root.rglob("*"))
        if p.is_file() and p not in {root / "manifest.json", root / "example.zip"}
    }


def seal(root):
    write(root / "manifest.json", inventory(root))


def verify(root):
    require(json.loads((root / "manifest.json").read_bytes()) == inventory(root), "manifest")
    if not (root / "example.zip").exists():
        return
    names = [*inventory(root), "manifest.json"]
    with ZipFile(root / "example.zip") as archive:
        require(archive.namelist() == names, "zip_files")
        for name in names:
            require(archive.read(name) == (root / name).read_bytes(), "zip_contents")


def confirm_details(root, key):
    report = json.loads((root / "report.json").read_bytes())[key]
    data = json.loads((root / key / "house.json").read_bytes())
    project.details(data, report)
    require(report["cuts"] == sum("cut" in p for p in data["decor"]["parts"]), "cuts")
    require(
        model_info((root / key / "scene.glb").read_bytes())
        == {k: report[k] for k in ("meshes", "scene_sha256")},
        "scene",
    )
    return data


def confirm(root):
    verify(root)
    a, b = (confirm_details(root, k) for k in ("original", "variant"))
    changes = json.loads((root / "changes.json").read_bytes())
    require(changes == project.compare(a, b), "changes")
    require(
        all(
            r["original"]["frame"] == [3, 1]
            and r["variant"]["frame"] == [3, 3]
            and abs(r["delta_m"]["bottom"] - 0.9) < 1e-6
            for r in changes
            if r["original"]["kind"] == "window"
        ),
        "panorama",
    )
    report = json.loads((root / "report.json").read_bytes())
    for k in ("original", "variant"):
        require(digest((root / k / "yard.json").read_bytes()) == report["yard"], "yard")
    require_modes(report["modes"])
    return report


def _metadata(path):
    data = json.loads(path.read_bytes())
    return {k: v for k, v in data.items() if k not in ("date", "git_sha")}


def compare(first, second):
    require(confirm(first) == confirm(second), "reports")
    a, b = inventory(first), inventory(second)
    require(a.keys() == b.keys(), "files")
    changed = [key for key, value in a.items() if b[key] != value]
    for key in changed:
        if key in ("original/scene.glb", "variant/scene.glb"):
            continue  # confirm сверил нормализованную сцену с общим отчётом
        if key == "samples/synthetic/_tokens.json":
            require(_metadata(first / key) == _metadata(second / key), "token_metadata")
        else:
            raise ValueError(f"Изменено содержимое {key}")
    return {"files": len(a), "byte_differences": changed}


def require_modes(rows):
    require([r["visible"] for r in rows] == [1, 11] and all(r["passed"] for r in rows), "modes")


def pack(root):
    seal(root)
    verify(root)
    names = [*inventory(root), "manifest.json"]
    with ZipFile(root / "example.zip", "x", ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(root / name, name)
    verify(root)


def representations(root, name, kind, value):
    data = measure.representations(kind, value)
    (root / f"{name}.yaml").write_text(data["yaml"])
    (root / f"{name}.txt").write_text(data["compact"] + "\n")


def build(site, root, cfg):
    original, variant, params, report = project.build(site, root, cfg)
    changes = project.compare(original, variant)
    write(root / "changes.json", changes)
    labels.plans(original, root / "original", report["original"], cfg)
    require(not any(p["passed"] for p in report["original"]["plan"].values()), "original_scale")
    sample, plans = labels.make(variant, root, report["variant"], cfg)
    report["language"] = language.export(sample, variant, root, cfg)
    representations(
        root, "house", "H1", sample.sheet.spec.model_dump(mode="json", exclude_defaults=True)
    )
    representations(root, "project", "G1", params)
    rows = labels.encode(sample, plans, root, cfg)
    require_modes(rows)
    report["modes"] = rows
    report["errors"] = {key: max(r[key] for r in rows) for key in ("opening_m", "zone_m")}
    report["family"] = project.KEY
    report["id"] = sample.id
    report["split"] = sample.split
    report["training"] = False
    report["yard"] = digest((root / "variant/yard.json").read_bytes())
    report["inputs"] = {
        key: digest((site / key).read_bytes())
        for key in ("catalog.json", "index.html", "pools/free-1.json", "gallery/projects.json")
    }
    before = report["original"]["applied"]
    after = report["variant"]["applied"]
    require(set(before) - set(after) == {30} and set(after) - set(before) == {42}, "decor_change")
    report["note"] = (
        "В галерее все девять окон начинаются от пола. При фиксации проёмов студия отключает "
        "панорамное остекление (№ 30). Появились каменные подоконники (№ 42), нижняя грань окон "
        "поднялась на 90 см. Переплёт изменился с 3 × 1 на 3 × 3. "
        "Оба варианта имеют по 15 деталей из 20."
    )
    write(root / "report.json", report)
    (root / "studio").mkdir()
    shutil.copyfile(site / "index.html", root / "studio/index.html")
    shutil.copyfile(Path(__file__).with_name("index.html"), root / "index.html")
    pack(root)
    confirm(root)
    return report


def publish(site, out):
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp)
        report = build(site.resolve(), root, config.load())
        root.rename(out)
    return report

"""Сводные таблицы и комплект галереи без весов и без сырых ручных планов."""
import csv
import json
import shutil
import sys
import zipfile
from pathlib import Path

from tools.hybrid.gf40.visual import SITE

DOCS = Path("docs/hybrid/gf40")
OUT = Path("outputs")
SRC = Path(__file__).parent


def read(path):
    return json.loads(path.read_text())


def install(viewer):
    static = SITE/"static"
    (SITE/"art").mkdir(parents=True, exist_ok=True)
    (static/"gen").mkdir(parents=True, exist_ok=True)
    project = Path("genfacade/viewer/static")
    for js in [*project.glob("house3d*.js"), project/"refusal.js", project/"gen/materials.js"]:
        shutil.copyfile(js, static/js.relative_to(project))
    for filename in ("three.module.js", "three-license.txt"):
        shutil.copyfile(viewer/filename, static/filename)
    for filename in ("index.html", "scene.html"):
        shutil.copyfile(SRC/filename, SITE/filename)


def layouts():
    for group, n in (("pilot", 72), ("manual", 30), ("rotation", 34)):
        catalog = read(OUT/f"catalogue-{group}.json")
        rows = read(OUT/f"{group}.json")
        if len(rows) != n:
            raise ValueError(group)
        for row in rows:
            if row["mode"] == "with_openings":
                row["catalogue"] = catalog[row["id"]]
            for arm, result in row.items():
                if isinstance(result, dict):
                    yield [group, row["id"], row["mode"], row.get("seed", 0), arm,
                           *result["window"], result["strict"][0], len(result["errors"])]


def edits():
    for group, n in (("agent", 24), ("pipeline", 34), ("text", 34)):
        data = read(SITE/f"{group}.json")
        if len(data) != n:
            raise ValueError(group)
        for name, row in data.items():
            for arm, history in row["arms"].items():
                last = history[-1]
                failed = [k for k, v in last.get("criteria", {"schema": False}).items() if not v]
                yield [group, name, arm, len(history), int(history[0]["success"]),
                       int(last["success"]), int(any(x["success"] for x in history)),
                       "|".join(failed)]


def write(filename, fields, records):
    with (DOCS/filename).open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(fields.split())
        writer.writerows(records)


def pack():
    shutil.copyfile(OUT/"vlm/series/vision.json", SITE/"vision.json")
    shutil.copyfile(OUT/"pairs/series/pairs.json", SITE/"visual-pairs.json")
    shutil.copyfile(DOCS/"results.md", SITE/"results.md")
    write("windows.csv", "series house mode decode_seed arm tp predicted target tp75 errors",
          layouts())
    write("edits.csv", "series task arm attempts first last oracle failed", edits())
    with zipfile.ZipFile(SITE/"data.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for path in [*DOCS.glob("*.csv"), *DOCS.glob("*.md"), OUT/"manual.json",
                     OUT/"rotation.json", *SITE.glob("*.json")]:
            z.write(path, path.name)
        for path in [OUT/"gpt/series/metrics.json", *OUT.glob("seeds/series/*/metrics.json")]:
            z.write(path, str(path.relative_to(OUT)))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        install(Path(sys.argv[1]))
    else:
        pack()

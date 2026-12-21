"""Publish only the four synthetic bundles and aggregate direction statistics."""

import json
import re
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from tools.hybrid.fresh.preview30 import render


def publish(studio, root):
    site = root / "site"
    rows = json.loads((root / "rows.json").read_text())
    directions = json.loads((root / "report.json").read_text())["directions"]
    if len(rows) != 4 or any(d["complete"] != 24 for d in directions.values()):
        raise ValueError("Для отчёта нужны полные пятёрки и четыре комплекта")
    if len({row["attempt"] for row in rows}) != 3 or rows[0]["href"] != rows[1]["href"]:
        raise ValueError("Изменились демонстрационные пары, обновите подписи")
    cards = []
    with (
        TemporaryDirectory(dir=root) as temp,
        ZipFile(site / "projects.zip", "w", ZIP_DEFLATED) as archive,
    ):
        preview = Path(temp).resolve()
        gallery = preview / "gallery"
        gallery.mkdir()
        shutil.copyfile(studio / "index.html", preview / "index.html")
        unique = {row["href"]: row for row in rows}
        (gallery / "projects.json").write_text(json.dumps(list(unique.values())))
        render(preview)
        for row in rows:
            key = row["id"]
            if not re.fullmatch(r"[a-z0-9-]+", key):
                raise ValueError("Некорректный id")
            folder = site / key
            checks = json.loads((folder / "checks.json").read_text())
            for name in [*checks["sha256"], "checks.json"]:
                if Path(name).name != name or (folder / name).is_symlink():
                    raise ValueError("Некорректный путь в комплекте")
                archive.write(folder / name, f"{key}/{name}")
            shutil.copyfile(gallery / unique[row["href"]]["image"], site / f"{key}.webp")
            cards.append(
                {
                    "id": key,
                    "attempt": row["attempt"],
                    "method": row["method"],
                    "windows": checks["windows"],
                    "walls": checks["walls"],
                    "description": (folder / "description.txt").read_text(),
                }
            )
    (site / "demo.json").write_text(json.dumps(dict(rows=cards, directions=directions)))
    shutil.copyfile(Path(__file__).with_suffix(".html"), site / "index.html")


if __name__ == "__main__":
    publish(Path(sys.argv[1]), Path(sys.argv[2]))

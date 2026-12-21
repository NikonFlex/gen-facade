"""Проверка и упаковка серии для просмотра gf#855."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from tools.hybrid.fresh.corpus33.shoot import check_rows, project
from tools.hybrid.fresh.world33 import description

HOUSE = ("project.json", "observed.json", "sheet.svg")
SITE = (
    "README.txt",
    "index.html",
    "ui.mjs",
    "style.css",
    "projects.json",
    "report.json",
    "studio/index.html",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def check_scene(card, scene):
    if scene["mode"] != "garden" or not scene.get("garden"):
        raise ValueError("Нет собранного сада")
    for field in ("floors", "openings", "applied", "skipped"):
        if card[field] != scene["house"][field]:
            raise ValueError(f"Подмена поля {field}")
    if card["floors"] not in (1, 2) or card["neighbours"] != len(scene["neighbours"]):
        raise ValueError("Нарушена этажность или число соседей")


def descriptions(site, card):
    base = site / "houses" / card["id"]
    raw, observed, sheet = [base / name for name in HOUSE]
    value = read(raw)
    if project(card) != value or sha(raw.read_bytes()) != card["hash"]:
        raise ValueError(f"{card['id']} · расходятся вход и ссылка")
    scene = read(observed)
    check_scene(card, scene)
    result = scene["garden"]
    if (result["style"], result["plot"]) != (card["garden"], card["plot"]):
        raise ValueError("Подмена участка")
    if not sheet.read_bytes().strip().endswith(b"</svg>"):
        raise ValueError("Повреждён фасад")
    forms = description.forms("G1", value)
    extra = {base / "project.yaml": forms["yaml"], base / "project.g1": forms["compact"]}
    for file, text in extra.items():
        if file.exists() and file.read_text() != text:
            raise ValueError(f"Изменено описание {file}")
        file.write_text(text)
    return [raw, observed, sheet, *extra]


def pack(site, files, out):
    if out.exists():
        raise FileExistsError(out)
    digests = {f.relative_to(site).as_posix(): sha(f.read_bytes()) for f in files}
    if len(files) != len(digests):
        raise ValueError("Повтор записи")
    with ZipFile(out, "x") as archive:
        for name in sorted(digests):
            archive.writestr(ZipInfo(name), (site / name).read_bytes(), compress_type=ZIP_DEFLATED)
        archive.writestr(ZipInfo("manifest.json"), json.dumps(digests, sort_keys=True, indent=2))


def verify(path):
    with ZipFile(path) as archive:
        digests = json.loads(archive.read("manifest.json"))
        if sorted(archive.namelist()) != sorted([*digests, "manifest.json"]):
            raise ValueError("Неполный архив или повтор имени")
        for name, digest in digests.items():
            if sha(archive.read(name)) != digest:
                raise ValueError(f"Изменён файл {name}")


def release(site, only_text=False):
    cards = read(site / "projects.json")
    check_rows(cards)
    report = read(site / "report.json")
    if [card["id"] for card in cards] != report["methods"]["D"]["ids"]:
        raise ValueError("Состав расходится с отбором")
    files = [site / name for name in SITE]
    for card in cards:
        files.extend(descriptions(site, card))
    if only_text:
        return
    images = [site / card["image"] for card in cards]
    if len({sha(f.read_bytes()) for f in images}) != len(cards):
        raise ValueError("Повтор снимка")
    temp = site.parent / "review.zip"
    final = site / "corpus.zip"
    if final.exists():
        raise FileExistsError(final)
    pack(site, files + images, temp)
    verify(temp)
    temp.rename(final)
    print(len(cards), len(files + images), sha(final.read_bytes()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("site", type=Path)
    cli.add_argument("--text-only", action="store_true")
    args = cli.parse_args()
    release(args.site, args.text_only)

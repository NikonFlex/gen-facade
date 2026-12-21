"""Проверка 48 домов и отдельного примера с низким крылом."""

import json
from pathlib import Path
from sys import argv

from defusedxml import ElementTree

from tools.hybrid.fresh.arch34.release import inspect
from tools.hybrid.fresh.corpus33 import release, shoot


def verify_house(site, card):
    base = site / "houses" / card["id"]
    audit = release.read(base / "audit.json")
    checks = inspect(site, card)
    for name in ("before", "site"):
        if not ElementTree.parse(base / f"{name}.svg").getroot().tag.endswith("svg"):
            raise ValueError(f"{name} · неверный чертёж")
    if card["comparison"] != audit["comparison"] or card["comparison"]["final"]["conflicts"]:
        raise ValueError("Разошлись проёмы и границы комнат")
    pairs = {"corner": "window_corner_distance", "pier": "pier_min", "aspect": "window_vertical_ru"}
    for field, key in pairs.items():
        if card["quality"][field] != checks[key]:
            raise ValueError(f"{base} · не совпадает проверка {field}")
    return checks


def export(site):
    cards = release.read(site / "projects.json")
    shoot.check_rows(cards)
    expected = {(i, j) for i in range(1, 25) for j in (1, 2)}
    if len(cards) != 48 or {(r["style"], r["floors"]) for r in cards} != expected:
        raise ValueError("Нарушена квота профиля и этажа")
    volumes = {r["signature"] for r in cards}
    report = release.read(site / "report.json")
    if len(volumes) != 48 or volumes & set(report["past"]) or report["training"] is not False:
        raise ValueError("Повтор дома или неверный статус")
    images = {release.sha((site / r["image"]).read_bytes()) for r in cards}
    if len(images) != 48:
        raise ValueError("Повтор снимка")
    checks = {r["id"]: verify_house(site, r) for r in cards}
    (site / "guidelines.json").write_text(json.dumps(checks, indent=2))
    for file in ("index.html", "summary.json", "project.json", "sheet.svg"):
        if not (site / "annex" / file).is_file():
            raise ValueError("Нет отдельного примера крыла")
    temp = site.parent / "review.zip"
    final = site / "corpus.zip"
    if final.exists():
        raise FileExistsError(final)
    files = [p for p in site.rglob("*") if p.is_file()]
    release.pack(site, files, temp)
    release.verify(temp)
    temp.rename(final)
    print(len(cards), len(files), release.sha(final.read_bytes()))


if __name__ == "__main__":
    export(Path(argv[1]))

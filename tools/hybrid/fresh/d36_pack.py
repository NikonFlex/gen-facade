"""Build the pair viewer and the annotated comparison as offline HTML files."""

import base64
import csv
import json
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from tools.hybrid.fresh.d36_sweep import ROOT, SRC, THREE, bundle

PUBLIC = ROOT / "gallery"


def defaults():
    keys, blank = {}, []
    tables = [p for d in ("views", "rows") for p in (ROOT / d).glob("*.tsv")]
    for file in sorted(tables):
        for row in csv.DictReader(file.open(), delimiter="\t"):
            az, score = int(row["az"]), int(row["px24"])
            if az >= 6:
                continue
            for a, b in [(row["a"], row["b"]), (row["b"], row["a"])]:
                key = "-".join((row["home"], a, b, row["white"]))
                if not score:
                    blank.append(key + "-" + str(az))
                if key not in keys or keys[key][0] < score:
                    keys[key] = (score, az)
    return {k: v[1] for k, v in keys.items()}, blank


def as_uri(path):
    return "data:image/webp;base64," + base64.b64encode(path.read_bytes()).decode()


def build_html(voting, embedded):
    file = "d36_pairs.html" if voting else "d36.html"
    template = (SRC / file).read_text().replace("/*STYLE*/", (SRC / "d36.css").read_text())
    start, blank = defaults()
    js = "window.defaults=" + json.dumps(start) + ";"
    if not voting:
        js += "window.blanks=" + json.dumps(blank) + ";"
    if embedded:
        photos = {p.stem: as_uri(p) for p in sorted((PUBLIC / "views").glob("*.webp"))}
        js += "window.photos=" + json.dumps(photos) + ";"
    if voting:
        pairs = (SRC / "d36_pairs.mjs").read_text().replace("export ", "")
        vote = (SRC / "d36_vote.mjs").read_text().split("\n", 1)[1]
        script = '<script type="module">' + pairs + vote + "</script>"
    else:
        script = bundle("d36_ui.mjs", ["d36_drawing"])
    return template.replace("/*DATA*/", js).replace("<!--MODULE-->", script)


def prepare():
    (PUBLIC / "views").mkdir(parents=True, exist_ok=True)
    for folder in ("views", "rows", "clear"):
        for path in (ROOT / folder).glob("*.webp"):
            shutil.copyfile(path, PUBLIC / "views" / path.name)
    (PUBLIC / "СТАРТ.txt").write_text(
        "GenFacade · 20 декабря 2026\n\n"
        "Распакуйте архив целиком. Подключение к сети не требуется.\n"
        "Для слепого просмотра откройте pairs.html до чтения разбора.\n"
        "Ответы сохраняются локально по кнопке в конце.\n"
        "Для сравнения с подписями, 3D и SVG откройте index.html.\n"
        "Сравнение методов по чертежам без анкет находится в D36-method.pdf.\n"
        "Краткий альбом находится в D36.pdf, описание опыта в data/d36.md.\n"
        "В glb лежат модели без участка. Первая цифра обозначает дом.\n"
        "Номера 02, 30 и 33 в пояснениях относятся к вопросам из data/criteria.tsv.\n"
    )
    for name, voting in [("index", False), ("pairs", True)]:
        (PUBLIC / (name + ".html")).write_text(build_html(voting, False))
        (ROOT / ("D36-" + name + ".html")).write_text(build_html(voting, True))
    shutil.copyfile(THREE.with_name("three-license.txt"), PUBLIC / "three-license.txt")
    shutil.copytree(ROOT / "export/glb", PUBLIC / "glb", dirs_exist_ok=True)


def package():
    if len(list((PUBLIC / "views").glob("*.webp"))) != 912:
        raise ValueError("Неполный комплект снимков")
    if len(list((PUBLIC / "glb").glob("*.glb"))) != 63:
        raise ValueError("Неполный комплект моделей")
    with ZipFile(ROOT / "D36.zip", "w", ZIP_DEFLATED) as archive:
        for name in ("index.html", "pairs.html", "СТАРТ.txt", "three-license.txt"):
            archive.write(PUBLIC / name, name)
        for mask in ("views/*.webp", "glb/*.glb"):
            for p in sorted(PUBLIC.glob(mask)):
                archive.write(p, p.relative_to(PUBLIC))
        archive.write(ROOT / "D36.pdf", "D36.pdf")
        archive.write(ROOT / "D36-method.pdf", "D36-method.pdf")
        include_tables(archive)


def include_tables(archive):
    archive.write("docs/ijs/criteria.tsv", "data/criteria.tsv")
    for p in sorted(Path("docs/hybrid").glob("d36*")):
        if p.is_file():
            archive.write(p, "data/" + p.name)
    for name in ("orbit", "row_orbit", "views", "rows", "clear"):
        for p in sorted((ROOT / name).glob("*.tsv")):
            archive.write(p, "data/raw/" + name + "/" + p.name)
    for name in ("noise.tsv", "changes.tsv"):
        archive.write(ROOT / name, "data/" + name)


if __name__ == "__main__":
    from tools.hybrid.fresh import d36_album, d36_brief

    prepare()
    d36_album.main()
    d36_brief.main()
    package()

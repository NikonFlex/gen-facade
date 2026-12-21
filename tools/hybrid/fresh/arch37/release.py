"""Проверка шеститипной серии с загрузкой данных и разбиением по семействам."""

from pathlib import Path
from shutil import copytree
from sys import argv
from xml.etree.ElementTree import tostring

from defusedxml.ElementTree import parse

from tools.hybrid.fresh.corpus33.release import read
from tools.hybrid.fresh.corpus36 import build, publish
from tools.hybrid.fresh.pilot33.generate import dumps

from . import history, split


def paired(controls):
    left, right = controls
    for a, b in zip(left, right, strict=True):
        if (a["id"], a["outline"]) != (b["id"], b["outline"]):
            raise ValueError("Разные задания в паре")
    metrics = [[history.geometry(r["pts"]) for r in series] for series in controls]
    result = {}
    for key in ("size", "plan", "shape", "coarse"):
        first, second = [[r[key] for r in batch] for batch in metrics]
        result[key] = {
            "distinct": [len(set(first)), len(set(second))],
            "shared": len(set(first).intersection(second)),
            "paired": sum(a == b for a, b in zip(first, second, strict=True)),
        }
    return result


def sizes(rows):
    return {
        "n": len(rows),
        "dimensions": len({(r["width"], r["depth"]) for r in rows}),
        "schemes": sorted({r["scheme"] for r in rows}),
        **{k: [min(r[k] for r in rows), max(r[k] for r in rows)] for k in ("width", "depth")},
        **{k: len({r[k] for r in rows}) for k in ("plan", "shape", "coarse")},
    }


def attach_design(site, rows, stats, design):
    if set(design["houses"]) != {r["id"] for r in rows}:
        raise ValueError("Состав архива отличается от утверждённых сцен")
    stats["design"] = design["totals"]
    (site / "design.json").write_text(dumps(design))
    for row in rows:
        key = row["id"]
        data = design["houses"][key]
        row["design"] = {k: data[k] for k in ("light", "pairs", "lost", "added", "removed")}
        (site / "houses" / key / "design.json").write_text(dumps(data))


def encode(dest):
    raw, site = dest / "raw", dest / "work"
    site.mkdir()
    rows, results, rejected = build.process(raw, site, read(raw / "rows.json"))
    if (dest / "design.json").exists():
        points = {
            k: [(round(x * 1e6), round(y * 1e6)) for x, y in result[0].plan.outline]
            for k, result in results.items()
        }
        families = split.balanced(rows, points)
    else:
        families = split.assign(rows)
    stats = {"families": families, "rejected": rejected}
    stats.update(build.write(site, rows, results))
    stats["inputs"] = split.audit(site, rows, build.settings())
    stats["sizes"] = {"all": sizes(rows)}
    for kind in sorted({r["outline"] for r in rows}):
        stats["sizes"][kind] = sizes([r for r in rows if r["outline"] == kind])
    stats["controls"] = paired(read(dest / "controls.json"))
    selection = read(dest / "pool" / "selection.json")
    (site / "selection.json").write_text(dumps(selection))
    stats["attempts"] = sum(len(r["attempts"]) for r in selection["log"])
    if (dest / "design.json").exists():
        attach_design(site, rows, stats, read(dest / "design.json"))
    (site / "projects.json").write_text(dumps(rows))
    (site / "measured.json").write_text(dumps(stats))
    print(stats["sizes"], flush=True)


def overview(site, row):
    folder = site / "houses" / row["id"]
    root = parse(folder / "floor1.svg").getroot()
    # Одинаковая область в метрах для всех карточек. Сохраняем исходный детальный лист.
    x = (row["width"] - 18) / 2
    root.set("viewBox", f"{x} -1.35 18 16")
    (folder / "overview.svg").write_bytes(tostring(root, encoding="utf-8"))


def customize(site, stats, rows):
    if stats["families"] != split.verify(rows):
        raise ValueError("Изменилось разбиение")
    for group in (stats["input"], stats["accepted"], *stats["parts"].values()):
        for key in stats["input"]["outline"]:
            group["pairs"].setdefault(key, [0, 0])
    for row in rows:
        overview(site, row)
    copytree(Path(__file__).with_name("gallery"), site, dirs_exist_ok=True)
    page = site / "index.html"
    html = (
        page.read_text().replace("3.6", "3.7").replace("относительно 3.5", "при привязке к сетке")
    )
    html = html.replace(
        '<a href="report.json">', '<a href="plans.html">Атлас планов</a><a href="report.json">'
    )
    if "design" in stats:
        html = html.replace("при привязке к сетке", "при подборе окон и деталей")
    page.write_text(html.replace('<html lang="ru">', '<html lang="ru" data-plans>'))


if __name__ == "__main__":
    root = Path(argv[2])
    if argv[1] == "encode":
        encode(root)
    elif argv[1] == "publish":
        publish.publish(root / "source", root / "work", customize=customize)
    else:
        raise ValueError("Ожидалось encode или publish")

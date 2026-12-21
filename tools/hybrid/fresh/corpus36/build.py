"""Два обучающих набора и исходные проекты одной серии, gf#858."""

from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path
from shutil import copytree
from sys import argv

from genfacade import config
from genfacade.datasets import store
from genfacade.render import svg
from genfacade.schema import Source
from tools.hybrid.fresh.corpus33 import release
from tools.hybrid.fresh.pilot33 import audit, check, families
from tools.hybrid.fresh.pilot33.generate import dumps

from . import labels, language, plans, split


@lru_cache(maxsize=1)
def settings():
    return config.load()


def encode(folder):
    cfg = settings()
    scene = release.read(folder / "observed.json")
    house = scene["geometry"]
    try:
        drawing, parsed = plans.make(house, cfg)
        sample, stats = labels.make(house, parsed, folder.name, cfg)
        record, words = language.make(sample, house, cfg)
        check.require(stats["windows"] == words["windows"], "window_count")
    except check.Reject as exc:
        return str(exc)
    return sample, record, stats, words, drawing


def prepare(folder, result, card, lighting):
    sample, record, stats, words, drawing = result
    key = card["id"]
    changes = release.read(folder / "changes.json")
    if record["id"] != sample.id or sample.id != key or stats["openings"] != card["openings"]:
        raise ValueError(f"{key} · изменена привязка записи")
    (folder / "genplan.svg").write_text(drawing)
    (folder / "target.svg").write_text(svg.sheet_svg(sample.sheet, settings(), annotations=False))
    (folder / "step1.json").write_text(dumps(record))
    language._example(folder, record)
    (folder / "labels.json").write_text(dumps(stats))
    return (
        card
        | families.keys(sample)
        | {
            "modes": stats["modes"],
            "text": words,
            "light": lighting[key],
            "roof_error_m": stats["roof_error_m"],
            "lost": changes["lost"],
            "pairs": changes["pairs"],
        }
    )


def process(raw, site, cards):
    lighting = release.read(raw.parent / "light.json")
    results = {}
    rejected = {c["id"]: c["error"] for c in cards if c.get("error") is not None}
    folders = [raw / c["id"] for c in cards if c.get("error") is None]
    with Pool(3) as pool:
        for folder, result in zip(folders, pool.imap(encode, folders), strict=True):
            if isinstance(result, str):
                rejected[folder.name] = result
            else:
                results[folder.name] = result
    rows = []
    for c in cards:
        key = c["id"]
        if key in rejected:
            continue
        folder = copytree(raw / key, site / "houses" / key)
        release.descriptions(site, c)
        rows.append(prepare(folder, results[key], c, lighting))
    print("Принято", len(rows), "Отказы", rejected, flush=True)
    return rows, results, rejected


def write(site, rows, results):
    batches = {part: [] for part in split.PARTS}
    for r in rows:
        sample, record = results[r["id"]][:2]
        sample.split = r["split"]
        store.write(sample, site)
        batches[r["split"]].append(record)
    store.write_manifest(site, Source.SYNTHETIC)
    one = language.write(site / "step1", batches)
    four = audit.step4(site, rows, settings())
    if four["houses"] != len(rows) or four["sequences"] != 2 * len(rows):
        raise ValueError("Неполная разметка")
    return {"step1": one, "step4": four}


def build(raw, site):
    cards = release.read(raw / "rows.json")
    site.mkdir()
    rows, results, rejected = process(raw, site, cards)
    stats = {"families": split.assign(rows), "rejected": rejected}
    stats.update(write(site, rows, results))
    (site / "projects.json").write_text(dumps(rows))
    (site / "measured.json").write_text(dumps(stats))
    print(stats, flush=True)


if __name__ == "__main__":
    build(Path(argv[1]), Path(argv[2]))

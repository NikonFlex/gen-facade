"""Слепая разметка одной стены на дом из сохранённых растров gf#616."""
import argparse
import json
import random
import shutil
from pathlib import Path

from PIL import Image

import facadebench
from genfacade.metrics import opening_matches
from genfacade.schema import Element, ElementClass, FacadeSheet, Mode
from tools.genbase import Kind

SEED = 724


def sample(ids):
    return random.Random(SEED).sample(sorted(ids), 12)  # noqa: S311 — выборка


def metres(box, pixels, size):
    left, top, right, bottom = box
    width, height = pixels
    if not (0 <= left < right <= width and 0 <= top < bottom <= height):
        raise ValueError(f"неверная рамка {box}")
    x, y = size
    return (left * x / width, (height - bottom) * y / height,
            (right - left) * x / width, (bottom - top) * y / height)


def single(path, index):
    sheet = FacadeSheet.model_validate_json(path.read_bytes())
    return sheet.model_copy(update={"facades": [sheet.facades[index]]})


def pack(root, out):
    out.mkdir(parents=True, exist_ok=False)
    images = root / "shift"
    rows = images / "report/benchmark"
    sources = {Kind.SDXL: Mode.BLIND, Kind.CNET: Mode.WITH_OPENINGS}
    paths = {k: rows / m / f"vectorizer-{k}" for k, m in sources.items()}
    ids = set.intersection(*({p.stem for p in path.glob("*.json")} for path in paths.values()))
    records, template = {}, {}
    for i, name in enumerate(sample(ids)):
        kind = list(sources)[i % len(sources)]
        mode = sources[kind]
        file = f"{name}.json"
        owl = paths[kind] / file
        rng = random.Random(f"{SEED}-{name}")  # noqa: S311 — выборка
        index = rng.randrange(len(json.loads(
            owl.read_bytes())["facades"]))
        stem = f"{name}__{index}.png"
        shutil.copyfile(images / kind.upper() / kind / "images" / stem, out / stem)
        seg = root / "baseline-lab" / mode / "seg" / file
        records[stem] = dict(kind=kind, mode=mode, owl=single(owl, index).model_dump(mode="json"),
                             seg=single(seg, index).model_dump(mode="json"))
        template[stem] = None
    (out / "automatic.json").write_text(json.dumps(records, indent=2))
    (out / "template.json").write_text(json.dumps(template, indent=2))
    html = Path(__file__).with_name("raster_pack.html").read_text()
    (out / "index.html").write_text(html.replace("__FILES__", json.dumps(template)))


def annotated(sheet, pixels, boxes):
    wall = sheet.facades[0]
    levels = sheet.spec.floor_levels()
    wall.elements = []
    for i, (kind, *coords) in enumerate(boxes):
        cls = ElementClass(kind)
        if cls not in opening_matches.MATCH_CLASSES:
            raise ValueError(kind)
        x, y, w, h = metres(coords, pixels, [wall.side.length_m, sheet.spec.eaves_m])
        floor = max(1, sum(edge <= y + h / 2 for edge in levels[:-1]))
        wall.elements.append(Element(id=str(i), cls=cls, x_m=x, y_m=y, w_m=w, h_m=h, floor=floor))
    return sheet


def score(out, labels):
    records = json.loads((out / "automatic.json").read_bytes())
    manual = json.loads(labels.read_bytes())
    if records.keys() != manual.keys() or None in manual.values():
        raise ValueError("нужны все стены, [] означает проверенную пустую стену")
    for stem, data in records.items():
        sheets = {key: FacadeSheet.model_validate(data[key]) for key in ("owl", "seg")}
        with Image.open(out / stem) as image:
            ref = annotated(sheets["owl"].model_copy(deep=True), image.size, manual[stem])
        task = facadebench.task_from_sheet(ref.model_dump(mode="json"), mode=data["mode"])
        for method, sheet in (sheets | {"manual": ref}).items():
            report = facadebench.evaluate(sheet.model_dump(mode="json"), task=task, profile="0.2.1")
            counts = opening_matches.house_counts(ref, sheet)
            yield dict(file=stem, kind=data["kind"], method=method, report=report.to_dict(),
                       counts={k: v[opening_matches.Threshold.LOOSE] for k, v in counts.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", type=Path)
    source.add_argument("--labels", type=Path)
    args = parser.parse_args()
    if args.root:
        pack(args.root, args.out)
    else:
        print(json.dumps(list(score(args.out, args.labels)), ensure_ascii=False))

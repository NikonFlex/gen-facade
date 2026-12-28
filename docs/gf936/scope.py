"""Материализовать отдельный срез DEV82 до карниза, сохраняя исходные проёмы."""

import csv
import json
import sys
from pathlib import Path
from shutil import copyfile

from families import reason


def scope(e, spec):
    sill = max(0, e["y_m"] - spec["plinth_m"])
    limit = sum(spec["floor_heights_m"])
    above = sill + e["h_m"] - limit
    if above <= 1e-7:
        return "wall"
    if above <= 0.01:
        return "boundary"
    return "upper" if sill >= limit else "crossing"


def filter_windows(facade, spec, row, writer):
    keep = []
    for item in facade["elements"]:
        if item["cls"] == "window":
            group = scope(item, spec)
            writer.writerow([row["id"], row["split"], facade["side"]["index"], item["id"], group])
            if group != "wall":
                continue
        keep.append(item)
    facade["elements"] = keep


def prepare(target):
    folder = target / "outputs/dev82-replay/manual"
    folder.mkdir(parents=True, exist_ok=False)
    (target / "outputs/gf934").mkdir()
    (target / "docs/data").mkdir(parents=True)
    table = Path("docs/data/dev82-v2.csv")
    copyfile(table, target / table)
    with (target / "windows.csv").open("w") as stream, table.open() as source:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "split", "side", "element", "scope"])
        for row in csv.DictReader(source):
            name = row["id"]
            if reason(row):
                continue
            path = Path("outputs/dev82-replay/manual") / (name + ".json")
            data = json.loads(path.read_bytes())
            if (data["id"], data["split"]) != (name, row["split"]) or data["split"] not in {
                "train",
                "val",
            }:
                raise ValueError(name)
            for facade in data["sheet"]["facades"]:
                filter_windows(facade, data["sheet"]["spec"], row, writer)
            (folder / path.name).write_text(json.dumps(data))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))

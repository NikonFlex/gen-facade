"""Описательный срез TRAIN. Параметры проектов не принимаются за нормы."""

import csv
import json
from statistics import median

from archive import OUT, read, write_csv

from lume.data.cottages import STOREY_M


def physical(rows):
    for record in rows:
        if record["split"] != "train":
            continue
        path = OUT.parent / "dev82-replay/manual" / (record["id"] + ".json")
        sheet = read(path)["sheet"]
        widths = [e["w_m"] for f in sheet["facades"] for e in f["elements"] if e["cls"] == "window"]
        yield dict(
            id=record["id"],
            clean=record["clean"],
            walls=len(sheet["facades"]),
            floor=sheet["spec"]["floor_heights_m"][0],
            longest=max(f["side"]["length_m"] for f in sheet["facades"]),
            widths=widths,
        )


def summary(source, rows):
    lengths = [x["longest"] for x in rows]
    floors = [x["floor"] for x in rows]
    sizes = [w for row in rows for w in row["widths"]]
    return dict(
        source=source,
        houses=len(rows),
        windows=len(sizes),
        count_median=median(len(x["widths"]) for x in rows),
        floor_median=median(floors),
        floor_3=sum(abs(f - 3) < 0.001 for f in floors),
        long_min=min(lengths),
        long_median=median(lengths),
        long_max=max(lengths),
        width_min=min(sizes),
        width_median=median(sizes),
        width_max=max(sizes),
        under=sum(w < 0.75 for w in sizes),
        over=sum(w > 2.0 for w in sizes),
    )


if __name__ == "__main__":
    with (OUT.parent / "dev82-replay/_results.csv").open() as stream:
        training = list(physical(csv.DictReader(stream)))
    with (OUT / "profiles.csv").open() as stream:
        showcase = [
            dict(
                widths=json.loads(row["input_widths"]), floor=STOREY_M, longest=float(row["width"])
            )
            for row in csv.DictReader(stream)
        ]
    write_csv(
        "geometry.csv",
        [
            summary("train", training),
            summary("strict", [x for x in training if x["clean"] == "1"]),
            summary("showcase_front_only", showcase),
        ],
    )

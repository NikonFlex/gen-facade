"""Структура осей проёмов. Проверка на парных нарушениях, отдельная от оценки сети."""

import csv
import json
import subprocess
import sys
from pathlib import Path
from statistics import median

from audit import BASE
from series_check import published


def nearest(boxes):
    result = []
    for wall, x, y, _top in boxes:
        below = [abs(x - x2) for w, x2, _, t2 in boxes if w == wall and t2 <= y]
        if below:
            result.append(min(below))
    return result


def real(d):
    return [
        (f["side"]["index"], o["x_m"] + o["w_m"] / 2, o["y_m"], o["y_m"] + o["h_m"])
        for f in d["sheet"]["facades"]
        for o in f["elements"]
        if o["cls"] == "window"
    ]


def synth(d):
    return [
        (o["wall_id"], o["offset_m"] + o["width_m"] / 2, o["sill_m"], o["sill_m"] + o["height_m"])
        for o in d["plan"]["openings"]
        if o["opening_id"] not in d["doors"]
    ]


def check_svg(svg):
    run = subprocess.run(
        ["/usr/bin/rsvg-convert", "-w", "128"], input=svg, capture_output=True, check=False
    )  # noqa: S603
    return run.returncode == 0 and run.stdout.startswith(b"\x89PNG")


def main(source, packages, images):
    groups = {"train": []}
    for r in csv.DictReader(open(BASE / "families.csv")):
        if r["split"] == "train" and not r["excluded"]:
            d = json.loads((source / (r["id"] + ".json")).read_text())
            if d["split"] != "train" or d["id"] != r["id"]:
                raise ValueError("TRAIN")
            groups["train"].append(real(d))
    for mode, rows in published(packages):
        groups[mode] = [synth(json.loads(row)) for row in rows]
    result = {}
    for name, cases in groups.items():
        scores = [x for boxes in cases for x in nearest(boxes)]
        result[name] = dict(
            houses=len(cases),
            eligible=sum(bool(nearest(boxes)) for boxes in cases),
            windows=len(scores),
            median_m=median(scores) if scores else None,
        )
    boxes = [("a", 1, 0, 2), ("a", 1, 3, 5)]
    result["aligned"] = nearest(boxes)
    result["shifted"] = nearest([boxes[0], ("a", 1.25, 3, 5)])
    svgs = [(images / f"{i}-facade.svg").read_bytes() for i in range(1, 101)]
    result["rendered"] = sum(check_svg(s) for s in svgs)
    result["rendered_truncated"] = sum(check_svg(s[: len(s) // 2]) for s in svgs)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))

"""Дополнительный срез после просмотра первых пар. Рамки окон на площадь стен."""

import csv
from collections import defaultdict
from math import hypot
from statistics import mean

from archive import OUT, read, write_csv


def ratios(row):
    k = row["id"]
    source = read(OUT.parent / f"dev82-replay/manual/{k}.json")["sheet"]
    branch = row["axes"] + "-" + row["method"]
    plan = read(OUT / f"v2-{row['seed']}" / f"{k}-{branch}.json")
    walls = plan["walls"]
    area = (
        sum(hypot(w["start"]["x"] - w["end"]["x"], w["start"]["y"] - w["end"]["y"]) for w in walls)
        * plan["wings"][0]["eave_height_m"]
    )
    truth = sum(
        e["w_m"] * e["h_m"]
        for f in source["facades"]
        for e in f["elements"]
        if e["cls"] == "window"
    )
    proposal = sum(
        o["width_m"] * o["height_m"] for o in plan["openings"] if not o["is_main_entrance"]
    )
    return truth / area, proposal / area


def main():
    grouped = defaultdict(list)
    with (OUT / "control-v2.csv").open() as stream:
        for row in csv.DictReader(stream):
            if row["sheet"] == "1":
                grouped[row["axes"] + "-" + row["method"]].append(ratios(row))
    write_csv(
        "glazing.csv",
        [
            dict(
                arm=k,
                n=len(values),
                ref=mean(a for a, b in values),
                prediction=mean(b for a, b in values),
                mae=mean(abs(a - b) for a, b in values),
            )
            for k, values in grouped.items()
        ],
    )


if __name__ == "__main__":
    main()

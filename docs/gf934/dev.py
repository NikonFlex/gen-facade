"""Контрольный импорт DEV82. Запуск из корня с PYTHONPATH=."""

import csv
import json
from math import dist
from pathlib import Path

from lume import contracts as c
from lume import data
from lume.data.cottages import flat_site, house_spec
from lume.data.study import Layout


def rows():
    with Path("docs/data/dev82-v2.csv").open() as f:
        for row in csv.DictReader(f):
            if row["clean"] == "1" and row["id"] not in {"st-24648", "st-51609"}:
                yield row["id"], row["split"]


def load(key, split):
    record = json.loads(Path(f"outputs/dev82-replay/manual/{key}.json").read_bytes())
    if record["id"] != key or record["split"] != split:
        raise ValueError("ID или сплит расходятся с манифестом")
    sheet, plan = record["sheet"], record["plan"]
    spec = sheet["spec"]
    levels = spec["floors"]
    outline = plan["outline"]
    xs, ys = zip(*outline, strict=True)
    pts = [c.Point2D(x=x - (min(xs) + max(xs)) / 2, y=y - min(ys)) for x, y in outline]
    walls = []
    entries = []
    for i, side in enumerate(plan["sides"]):
        j = (i + 1) % len(pts)
        if i != side["index"] or abs(dist(outline[i], outline[j]) - side["length_m"]) >= 1e-4:
            raise ValueError("Индекс или длина стороны не совпадают")
        walls.append(c.WallSegment(wall_id=f"wall-{i}", wing_id="main", start=pts[i], end=pts[j]))
        for o in side["openings"]:
            if o["kind"] == "entrance" and not entries:
                entries.append(
                    c.PlanOpening(
                        opening_id="door",
                        wall_id=f"wall-{i}",
                        offset_m=o["x_m"],
                        width_m=o["width_m"],
                        height_m=2.1,
                        sill_m=0,
                        is_main_entrance=True,
                    )
                )
    wing = c.WingSpec(
        wing_id="main",
        full_storeys=levels,
        has_attic=False,
        eave_height_m=sum(spec["floor_heights_m"]),
    )
    blank = c.PlanIR(
        plan_id=key,
        input_format=c.InputFormat.METRIC_JSON,
        mode=c.PlanMode.BLANK_CUBE,
        contour_shape=c.ContourShape.RECTANGLE if len(walls) == 4 else c.ContourShape.COMPLEX,
        scale_origin=c.ScaleOrigin.METRIC_NATIVE,
        building_kind=c.BuildingKind.COTTAGE,
        wings=(wing,),
        walls=tuple(walls),
        openings=tuple(entries),
        forbidden_zones_floor1=(),
    )
    windows = []
    for f in sheet["facades"]:
        i = f["side"]["index"]
        for e in f["elements"]:
            if e["cls"] == "window":
                windows.append(
                    c.PlanOpening(
                        opening_id=f"win-{len(windows)}",
                        wall_id=f"wall-{i}",
                        offset_m=e["x_m"],
                        width_m=e["w_m"],
                        height_m=e["h_m"],
                        sill_m=max(0, e["y_m"] - spec["plinth_m"]),
                        is_main_entrance=False,
                    )
                )
    style = house_spec(data.Recipe(full_storeys=levels), c.make_rng(1)).model_copy(
        update=dict(palette=c.get_style_rule(1).palette)
    )
    return Layout(
        plan=blank, windows=tuple(windows), spec=style, site=flat_site(), seed=int(key[3:])
    )


if __name__ == "__main__":
    from lume.pipeline.corpus import layout_house

    for key, split in rows():
        try:
            item = load(key, split)
            h = layout_house(item)
            print(
                key,
                split,
                "ok",
                len(item.windows),
                len(h.compiled.slots),
                h.compiled.problem.certificates.z_minus,
            )
        except Exception as exc:
            print(key, split, type(exc).__name__, str(exc)[:180])

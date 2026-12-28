"""Замер gf#934 на 24 профилях. Запуск из корня с PYTHONPATH=."""

import csv
import json
from collections import Counter
from pathlib import Path

from lume.cli.executor import _ablation
from lume.data.cottages import _selection
from lume.pipeline.showcase import build_showcase_gallery, render_showcase_views


def evidence():
    source = Path("docs/research/styles-24x183.tsv")
    registry = json.loads(Path("lume/contracts/data/styles_24x183.json").read_text())
    with source.open() as stream:
        table = {int(r["item"]): r for r in csv.DictReader(stream, delimiter="\t")}
    items = {r["item_id"]: r for r in registry["items"]}
    if len(table) != 183 or table.keys() != items.keys() or len(registry["profiles"]) != 24:
        raise ValueError("Размер матрицы изменился")
    for number, item in items.items():
        row = table[number]
        codes = {str(i): row[str(i)] for i in range(1, 25)}
        if codes != item["evidence_by_profile"] or row["G"] != item["geometry_rule"]:
            raise ValueError(f"Расхождение TSV и JSON в строке {number}")
    return table


def layout(item):
    grid = item.rich_case.case.grid
    source = item.rich_case.case.inputs.plan
    doors = set(item.rich_case.door_kinds)
    windows = [o for o in source.openings if o.opening_id not in doors]
    return {
        "input": len(source.openings),
        "fixed": len(grid.fixed_openings),
        "output": len(item.plan.openings),
        "windows": len(windows),
        "sides": len(source.walls),
        "input_widths": json.dumps([o.width_m for o in windows]),
    }


def preview(item):
    details = item.details.model_copy(update={"decor_placements": ()})
    bare = item.model_copy(update={"details": details})
    for name, variant in (("full", item), ("bare", bare)):
        vector = render_showcase_views(variant)["facade.svg"]
        path = Path("outputs/gf934/preview") / f"{item.style_profile_id}-{name}.svg"
        path.write_bytes(vector)
        path.with_suffix(".json").write_text(
            json.dumps(
                {
                    "profile": item.style_profile_id,
                    "seed": item.seed,
                    "variant": name,
                    "model": "AnalyticPrior",
                    "revision": "cae8ddfb",
                    "date": "2026-12-27",
                }
            )
        )


def measurement(item, table):
    profile = item.style_profile_id
    preview(item)
    result = _ablation(item)
    full, bare = result["full"], result["without_decor"]
    cells = {key: row[str(profile)] for key, row in table.items()}
    codes = Counter(cells.values())
    chosen = Counter(cells[i] for i in _selection(profile))
    details = item.details.decor_placements
    observed = Counter(cells.get(d.catalog_item_id, "outside") for d in details)
    return {
        "profile": profile,
        "seed": item.seed,
        "name": item.style_label,
        **{c: codes[c] for c in "EVH?"},
        **{"selected_" + c: chosen[c] for c in "EVH?"},
        "decor": len(details),
        "ids": ",".join(str(d.catalog_item_id) for d in details),
        "sources": json.dumps(observed, sort_keys=True),
        "attested": full["style_attested_ratio"],
        "alignment": full["alignment_score"],
        "bare": bare["alignment_score"],
        "delta": bare["alignment_score"] - full["alignment_score"],
        "width": item.plan.walls[0].end.x - item.plan.walls[0].start.x,
        "palette": full["style_palette_match"],
        **layout(item),
    }


def main():
    table = evidence()
    rows = [measurement(item, table) for item in build_showcase_gallery()]
    with Path("outputs/gf934/profiles.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()

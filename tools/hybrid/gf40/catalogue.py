"""Как далеко зайдёт таблица высот по одной ширине, без GPT?"""
import json
from collections import Counter, defaultdict
from pathlib import Path

from genfacade import baselines, config
from genfacade.datasets import store
from genfacade.schema import ElementClass, FacadeSheet, Mode, Source
from genfacade.train import evaluate
from tools.hybrid.gf40 import visual
from tools.hybrid.gf40.generalize import examples
from tools.hybrid.gf40.measure import measure
from tools.hybrid.gf40.transfer import elements, strict

ROOT = Path("tmp/catalogue")


def catalogue(ids):
    samples = defaultdict(Counter)
    for k in sorted(ids):
        if ids[k] != "train":
            continue
        sheet = store.read(ROOT, Source.SYNTHETIC, k).sheet
        for _, w in elements(sheet, ElementClass.WINDOW):
            if w.floor == 1:
                samples[round(w.w_m, 2)][round(w.y_m - sheet.spec.plinth_m, 2),
                                         round(w.h_m, 2)] += 1
    return {width: min(counts, key=lambda x: (-counts[x], x)) for width, counts in samples.items()}


def fill(sheet, table):
    levels = sheet.spec.floor_levels()
    for _, w in elements(sheet, ElementClass.WINDOW):
        key = min(table, key=lambda x: (round(abs(x-w.w_m), 4), x))
        offset, height = table[key]
        w.y_m = levels[w.floor-1]+offset
        w.h_m = height
    return sheet


def run(manual):
    ids = strict(ROOT)
    table, cfg = catalogue(ids), config.load()
    pilot = {k: store.read(ROOT, Source.SYNTHETIC, k) for k, s in ids.items() if s == "val"}
    for group, samples in (("pilot", pilot), ("manual", examples(manual, ROOT, "manual")),
                           ("rotation", examples(Path("outputs/hold/work"), ROOT, "rotation"))):
        rows = []
        pilot_data = {}
        for name, sample in samples.items():
            bare = evaluate._as_input(sample.sheet, Mode.WITH_OPENINGS)
            result = fill(baselines.genplan(bare, cfg), table)
            if group == "pilot":
                target = FacadeSheet.model_validate_json(
                    (visual.ART/f"{name}-with_openings.json").read_text())
                pilot_data[name] = measure(target, result, cfg, name+"-catalogue")
                rows.append(pilot_data[name])
            else:
                rows.append(measure(sample.sheet, result, cfg))
        if pilot_data:
            (visual.SITE/"catalogue.json").write_text(json.dumps(pilot_data))
        stats = dict(zip(samples, rows, strict=True))
        Path(f"outputs/catalogue-{group}.json").write_text(json.dumps(stats))
        print(group, len(rows), sum(not r["errors"] for r in rows))
        for key in ("window", "strict", "first", "second"):
            a, b, c = map(sum, zip(*(r[key] for r in rows), strict=True))
            print(key, a, b, c, round(2*a/(b+c), 4))


if __name__ == "__main__":
    import sys

    run(Path(sys.argv[1]))

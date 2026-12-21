"""Сверка с ответами GPU, контроль IoU и парная повторная выборка по домам."""
import json
import sys
from pathlib import Path

import numpy as np

from genfacade import baselines, config
from genfacade.datasets import store
from genfacade.metrics.measures import floor_of
from genfacade.render.svg import sheet_svg
from genfacade.schema import ElementClass, Mode, Source, Split
from genfacade.snap import snap, snap_side
from genfacade.train import evaluate, fit, tokens
from genfacade.validate import errors, validate_svg
from tools.hybrid.gf40 import visual
from tools.hybrid.gf40.generalize import combined
from tools.hybrid.gf40.transfer import matches, strict

OUT = Path("outputs")
WINDOW = ElementClass.WINDOW


def subset(sheet, floor):
    return sheet.model_copy(update={"facades": [
        f.model_copy(update={"elements": [e for e in f.elements
                                          if floor_of(e, sheet.spec) == floor]})
        for f in sheet.facades]})


def measure(target, pred, cfg, key=None):
    if key:
        visual.save(key, pred, cfg)
    return dict(image=key, window=matches(target, pred, WINDOW),
                strict=matches(target, pred, WINDOW, .75),
                door=matches(target, pred, ElementClass.DOOR),
                first=matches(subset(target, 1), subset(pred, 1), WINDOW),
                second=matches(subset(target, 2), subset(pred, 2), WINDOW),
                errors=[v.message for v in errors(validate_svg(sheet_svg(pred, cfg), pred,
                                                               cfg.checks))])


def pilot():
    src = OUT/"gpt/series"
    root = Path("tmp/measure")
    strict(root)
    (root/"data.toml").write_text(f'[paths]\nsamples_dir="{root}"\n')
    cfg = config.load(root)
    data = fit.load(Source.SYNTHETIC, cfg)
    cases = evaluate.cases(data.parts[Split.VAL], list(range(24)), Source.SYNTHETIC, cfg)
    for c in cases:
        target = snap(evaluate.judge(c.reference, c, data.words, cfg).sheet, cfg.checks)
        base = f"{c.sample}-{c.mode}"
        visual.save(base, target, cfg)
        rule = measure(target, baselines.genplan(c.bare, cfg), cfg, base+"-rule")
        for seed in range(3):
            row = dict(id=c.sample, mode=c.mode, seed=seed, rule=rule)
            for arm in ("initial", "adapted"):
                doc = json.loads((src/arm/str(seed)/f"{base}.json").read_text())
                raw = evaluate.judge(doc["answer"], c, data.words, cfg).sheet
                axes = raw.model_copy(update={"facades": [
                    snap_side(f, cfg.checks, raw.spec.floors) for f in raw.facades]})
                key = f"{base}-{seed}-{arm}"
                row[arm] = measure(target, snap(raw, cfg.checks), cfg, key)
                if list(row[arm]["window"]) != doc["window"]:
                    raise ValueError(key)
                image = key+"-raw" if doc["violations"] else None
                row[arm+"Raw"] = measure(target, raw, cfg, image)
                row[arm+"Axes"] = measure(target, axes, cfg)
            yield row


def external(group, manual):
    cfg = config.load()
    vocab = tokens.vocabulary(cfg)
    records = {}
    for arm in ("initial", "adapted", "seed1", "seed2"):
        path = OUT/group/f"{arm}.json"
        if not path.exists():
            continue
        for r in json.loads(path.read_text())["rows"]:
            uid, mode = r["id"], Mode(r["mode"])
            target = (store.read(manual, Source.MANUAL, uid) if group == "manual" else
                      store.read(OUT/"hold/work", Source.SYNTHETIC, uid[3:])).sheet
            bare = evaluate._as_input(target, mode)
            case = evaluate.Case(uid, mode, [], [], bare)
            raw = evaluate.judge(r["answer"], case, vocab, cfg).sheet
            pred = snap(raw, cfg.checks)
            rule = baselines.genplan(bare, cfg)
            row = records.setdefault((uid, mode), dict(id=uid, mode=mode))
            if "rule" not in row:
                row["rule"] = measure(target, rule, cfg)
            row[arm] = measure(target, pred, cfg)
            if list(row[arm]["window"]) != r["learned"]["window"]:
                raise ValueError(uid)
            if mode == Mode.WITH_OPENINGS and arm != "initial":
                row[arm+"Mix"] = measure(target, combined(pred, rule), cfg)
    return list(records.values())


def f1(counts):
    a, b, c = np.moveaxis(counts, -1, 0)
    return 2*a/np.maximum(b+c, 1)


def summary(rows):
    for mode in Mode:
        group = [r for r in rows if r["mode"] == mode]
        ids = sorted({r["id"] for r in group})
        draw = np.random.default_rng(860).integers(len(ids), size=(10000, len(ids)))
        print(mode, len(ids), "F1 .50 .75 1эт 2эт двери | годны | интервал дельты к исходной")
        base = ["initial", "adapted", "rule"]
        for arm in base + [k for k in group[0] if k not in ("id", "mode", "seed", *base)]:
            def totals(key, field="window", group=group, ids=ids):
                return np.array([np.sum([r[key][field] for r in group if r["id"] == i], axis=0)
                                 for i in ids])
            delta = f1(totals(arm)[draw].sum(axis=1))-f1(totals("initial")[draw].sum(axis=1))
            print(arm, *[round(f1(totals(arm, k).sum(axis=0)), 3)
                         for k in ("window", "strict", "first", "second", "door")],
                  sum(not r[arm]["errors"] for r in group),
                  np.round(np.quantile(delta, [.025, .975]), 3))
            if arm == "adapted":
                diff = f1(totals(arm))-f1(totals("initial"))
                print("домов +/=/−", sum(diff > 0), sum(diff == 0), sum(diff < 0))


if __name__ == "__main__":
    for group in sys.argv[2:] or ("pilot", "manual", "rotation"):
        result = list(pilot()) if group == "pilot" else external(group, Path(sys.argv[1]))
        (OUT/f"{group}.json").write_text(json.dumps(result, ensure_ascii=False))
        if group == "pilot":
            (visual.SITE/"layout.json").write_text(json.dumps(result, ensure_ascii=False))
        print(group)
        summary(result)

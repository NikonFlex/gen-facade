"""411000. Не менять порядок задач между стартами, сохранять ответы до оценки."""
import json
import sys
from pathlib import Path

import torch

from genfacade import baselines, config
from genfacade.datasets import store
from genfacade.models.layout import Layout
from genfacade.schema import ElementClass, Mode, Source
from genfacade.snap import snap
from genfacade.train import constraints, evaluate, sampling
from genfacade.validate import errors, validate_svg
from tools.hybrid.gf40 import catalogue, generalize, transfer
from tools.hybrid.gf40.measure import sheet_svg

ROOT = Path("outputs/fresh/external")
OUT = Path("outputs/night")
WEIGHTS = (Path("../gen-facade/data/models/champion-49796572411/train-49796572411/model.pt"),
           Path("outputs/gpt/series/adapted.pt"))
ARMS = ("initial", "adapted")


def diversity(sheets):
    valid = [s for s in sheets if s is not None]
    signatures = {tuple(sorted((side, *(round(x, 3) for x in (e.x_m, e.y_m, e.w_m, e.h_m)))
                               for side, e in transfer.elements(s, ElementClass.WINDOW)))
                  for s in valid}
    return len(valid), len(signatures)


def corpus():
    samples = generalize.examples(ROOT, OUT, "rotation")
    return {"r2-"+k[3:]: s for k, s in samples.items()}


def register(samples):
    old = OUT/"input"
    val = [store.read(old, Source.SYNTHETIC, k).plan.outline
           for k, v in json.loads((old/"ids.json").read_text()).items() if v == "val"]
    previous = json.loads(Path("outputs/rotation/adapted.json").read_text())["ids"]
    val += [store.read(Path("outputs/hold/work"), Source.SYNTHETIC, k[3:]).plan.outline
            for k in previous]
    clean = [k for k, s in samples.items() if generalize.distant(s.plan.outline, val)]
    record = dict(ids=list(samples), unseen=clean, seeds=list(transfer.SEEDS))
    manifest = OUT/"manifest.json"
    if manifest.exists() and json.loads(manifest.read_text()) != record:
        raise ValueError("изменился состав серии")
    manifest.write_text(json.dumps(record))
    print(record, flush=True)


def path(arm, seed, start):
    return OUT/f"{arm}-{seed}-{start}.json"


def decode(samples, cfg):
    cases = [(k, mode, evaluate._as_input(s.sheet, mode))
             for k, s in samples.items() for mode in Mode]
    for seed in transfer.SEEDS:
        for arm, weights in zip(ARMS, WEIGHTS, strict=True):
            model = Layout(weights, cfg.models.layout)
            for i in range(0, len(cases), 8):
                dest = path(arm, seed, i)
                batch = cases[i:i+8]
                if dest.exists():
                    if [(r["id"], r["mode"]) for r in json.loads(dest.read_text())] != [
                            (k, m) for k, m, _ in batch]:
                        raise ValueError(dest)
                    continue
                prompts = [sampling.Prompt(model.prompt(b, m, cfg).ids,
                           constraints.guard(b, m, model.vocab, cfg)) for _, m, b in batch]
                torch.manual_seed(seed)
                answers = sampling.answer_all(model.sampler, prompts, cfg.models.layout, 8)
                rows = [dict(id=k, mode=m, answer=a)
                        for (k, m, _), a in zip(batch, answers, strict=True)]
                part = dest.with_suffix(".part")
                part.write_text(json.dumps(rows))
                part.replace(dest)
                print(dest, flush=True)


def verify(s, target, cfg):
    stats = generalize.measures(target, s, cfg)
    stats["errors"] = ([e.message for e in errors(validate_svg(sheet_svg(s, cfg), s, cfg.checks))]
                       if s else ["parse"])
    return stats


def evaluate_all(samples, cfg):
    from genfacade.train import tokens

    table = catalogue.catalogue(transfer.strict(catalogue.ROOT))
    words = tokens.vocabulary(cfg)
    records, unique, controls = [], {}, {}
    for seed in transfer.SEEDS:
        for start in range(0, len(samples)*2, 8):
            pairs = [json.loads(path(a, seed, start).read_text()) for a in ARMS]
            for batch in zip(*pairs, strict=True):
                name, mode = batch[0]["id"], Mode(batch[0]["mode"])
                target = samples[name].sheet
                bare = evaluate._as_input(target, mode)
                case = evaluate.Case(name, mode, [], [], bare)
                rule = baselines.genplan(bare, cfg)
                base = f"{name}-{mode}"
                if base not in controls:
                    controls[base] = dict(rule=verify(rule, target, cfg))
                    if mode == Mode.WITH_OPENINGS:
                        cat = catalogue.fill(rule.model_copy(deep=True), table)
                        controls[base]["catalogue"] = verify(cat, target, cfg)
                row = dict(id=name, mode=mode, seed=seed, **controls[base])
                for arm, r in zip(ARMS, batch, strict=True):
                    if (name, mode) != (r["id"], r["mode"]):
                        raise ValueError(name)
                    j = evaluate.judge(r["answer"], case, words, cfg)
                    pred = snap(j.sheet, cfg.checks) if j.sheet else None
                    row[arm] = verify(pred, target, cfg)
                    if mode == Mode.WITH_OPENINGS and arm == "adapted":
                        mix = generalize.combined(pred, rule) if pred else None
                        row["mix"] = verify(mix, target, cfg)
                    key = f"{base}-{arm}"
                    unique.setdefault(key, []).append(None if row[arm]["errors"] else pred)
                    if pred:
                        (OUT/f"{key}-{seed}.sheet").write_text(pred.model_dump_json())
                records.append(row)
    (OUT/"rows.json").write_text(json.dumps(records, ensure_ascii=False))
    (OUT/"diversity.json").write_text(json.dumps({k: diversity(v) for k, v in unique.items()}))


if __name__ == "__main__":
    data = corpus()
    register(data)
    if "decode" in sys.argv:
        decode(data, config.load())
    if "score" in sys.argv:
        evaluate_all(data, config.load())

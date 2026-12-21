"""Парный пилот gf#860. Обе маски, без подбора эпохи по val."""
import hashlib
import json
import sys
import time
import zipfile
from pathlib import Path

import numpy
import torch

from genfacade import config
from genfacade.metrics.damage import iou
from genfacade.metrics.house_plan import maximum_matching
from genfacade.render.svg import sheet_svg
from genfacade.schema import ElementClass, Source, Split
from genfacade.snap import snap
from genfacade.train import constraints, evaluate, fit, sampling

ARCHIVE = Path(__file__).with_name("strict.zip")
DIGEST = "0ce1924157590c4a23ade28d78d759a576aaba2a84f2e964bba4e128e2242ea9"
WEIGHTS = "89c71653f29dd99df37f1d3ee7deeeb0aa99c36389d3ecfc45b49d643f328c82"
DEV = ("h02", "h04")
SEEDS = (0, 1, 2)
EPOCHS = 8


def strict(root):
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("изменился выпуск 391000")
    with zipfile.ZipFile(ARCHIVE) as archive:
        archive.extractall(root)
    ids = json.loads((root / "ids.json").read_text())
    if (len(ids), list(ids.values()).count("train")) != (43, 31):
        raise ValueError("разбиение 31/12")
    return ids


def elements(sheet, cls):
    return [(f.side.index, e) for f in sheet.facades
            for e in f.elements if e.cls == cls] if sheet else []


def matches(target, actual, cls, threshold=.5):
    ref, got = elements(target, cls), elements(actual, cls)
    edges = [[j for j, (side, b) in enumerate(got) if side == i and iou(a, b) >= threshold]
             for i, a in ref]
    return len(maximum_matching(edges)), len(got), len(ref)


def setup(root, model):
    if hashlib.sha256(model.read_bytes()).hexdigest() != WEIGHTS:
        raise ValueError("ожидается train-49796572411")
    ids = strict(root)
    (root / "data.toml").write_text(f'[paths]\nsamples_dir="{root}"\n')
    (root / "train.toml").write_text(
        f'[fit]\ninit="{model}"\nepochs={EPOCHS}\nbatch=8\nwarmup_steps=4\nlr=0.0001\nmin_lr=0.00001\n')
    cfg = config.load(root)
    data = fit.load(Source.SYNTHETIC, cfg)
    for split in (Split.TRAIN, Split.VAL):
        names = sorted(k for k, v in ids.items() if v == split)
        if sorted(data.parts[split].sample) != sorted(names * 2):
            raise ValueError(f"не совпадают записи {split}")
    torch.manual_seed(0)
    return cfg, fit.Trainer(data, cfg)


def export(path, case, judged, cfg):
    sheet = snap(judged.sheet, cfg.checks) if judged.sheet else None
    if sheet:
        path.with_suffix(".svg").write_text(sheet_svg(sheet, cfg))
    stats = dict(id=case.sample, mode=case.mode, error=judged.error,
                 raw=[v.rule for v in judged.raw], violations=[v.rule for v in judged.snapped])
    return stats, sheet


def compare(folder, case, answer, ctx):
    trainer, cfg = ctx
    words = trainer.data.words
    ref = evaluate.judge(case.reference, case, words, cfg)
    if ref.error or ref.snapped:
        raise ValueError(f"эталон {case.sample}: {ref.error} {ref.snapped}")
    target = snap(ref.sheet, cfg.checks)
    path = folder / f"{case.sample}-{case.mode}"
    stats, sheet = export(path, case, evaluate.judge(answer, case, words, cfg), cfg)
    for cls in (ElementClass.WINDOW, ElementClass.DOOR):
        stats[cls] = matches(target, sheet, cls)
    detail = dict(stats, answer=answer, sheet=sheet.model_dump(mode="json") if sheet else None)
    path.with_suffix(".json").write_text(json.dumps(detail, ensure_ascii=False))
    return stats


def measure(folder, cases, seed, ctx):
    trainer, cfg = ctx
    folder.mkdir(parents=True)
    vocab = constraints.Vocab(trainer.data.words)
    prompts = [sampling.Prompt(c.prompt, constraints.guard(c.bare, c.mode, vocab, cfg))
               for c in cases]
    torch.manual_seed(seed)
    start = time.monotonic()
    answers = sampling.answer_all(trainer.sampler, prompts, cfg.models.layout, 8)
    rows = [compare(folder, c, a, ctx) for c, a in zip(cases, answers, strict=True)]
    print(folder, "сек", round(time.monotonic()-start, 2), "разобрано",
          sum(r["error"] is None for r in rows), "из", len(rows), flush=True)
    return rows


def branch(out, cases, ctx, smoke):
    trainer, cfg = ctx
    split = Split.TRAIN if smoke else Split.VAL
    result = {"nll": trainer.evaluate(split), "seeds": {}}
    for seed in SEEDS[:1] if smoke else SEEDS:
        result["seeds"][seed] = measure(out / str(seed), cases, seed, ctx)
    return result


def run(out, model, smoke):
    cfg, trainer = setup(out / "input", model)
    print(trainer.device, trainer.data.longest, flush=True)
    if not smoke and not trainer.cuda:
        raise RuntimeError("серия требует GPU")
    part = trainer.data.parts[Split.TRAIN if smoke else Split.VAL]
    rows = [i for i, k in enumerate(part.sample) if not smoke or k in DEV]
    cases = evaluate.cases(part, rows, Source.SYNTHETIC, cfg)
    ctx = trainer, cfg
    report = {"initial": branch(out / "initial", cases, ctx, smoke)}
    if smoke and not any(r["error"] is None for r in report["initial"]["seeds"][0]):
        raise ValueError("ни один ответ GPT не разобран, серия остановлена")
    if not smoke:
        torch.manual_seed(0)
        rng = numpy.random.default_rng(0)
        report["loss"] = [trainer.epoch(rng) for _ in range(EPOCHS)]
        fit._save(trainer, trainer.data, out / "adapted.pt")
        report["adapted"] = branch(out / "adapted", cases, ctx, smoke)
    (out / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print("loss", report.get("loss"), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), "--smoke" in sys.argv)

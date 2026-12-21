"""Два дополнительных контроля переноса модели, одинаковые условия для обоих весов."""
import hashlib
import json
import sys
import time
from pathlib import Path

import torch

from genfacade import baselines, config, parts
from genfacade.datasets import store
from genfacade.models.layout import Layout
from genfacade.schema import ElementClass, Mode, Source, Split
from genfacade.snap import snap
from genfacade.train import constraints, evaluate, sampling
from genfacade.validate import errors, validate
from tools.hybrid.fresh.arch37 import history, split
from tools.hybrid.gf40.transfer import matches, strict


def distant(points, references):
    current = history.geometry(points)
    for outline in references:
        known = history.geometry(outline)
        if any(current[k] == known[k] for k in ("plan", "shape", "coarse")):
            return False
        d = split._distance(points, outline)
        if d is not None and d <= .05 + 1e-12:
            return False
    return True


def examples(root, out, group):
    if group == "manual":
        paths = sorted((root/"manual").glob("*.json"))
        names = [p.stem for p in paths if '"split": "val"' in p.read_text()[:250]]
        if len(names) != 15:
            raise ValueError("изменился состав manual val")
        samples = [store.read(root, Source.MANUAL, k) for k in names]
        if not all(s.split == Split.VAL for s in samples):
            raise ValueError("чужая часть корпуса")
        return {s.id: s for s in samples}
    ids = strict(out/"input")
    train = [store.read(out/"input", Source.SYNTHETIC, k).plan.outline
             for k, v in ids.items() if v == Split.TRAIN]
    rows = [store.read(root, Source.SYNTHETIC, k) for k in store.ids(root, Source.SYNTHETIC)]
    return {"r1-"+s.id: s for s in rows if distant(s.plan.outline, train)}


def measures(target, sheet, cfg):
    violations = [e.rule for e in errors(validate(sheet, cfg.checks))] if sheet else ["parse"]
    return dict(violations=violations, window=matches(target, sheet, ElementClass.WINDOW),
                door=matches(target, sheet, ElementClass.DOOR))


def combined(sheet, rule):
    """Только диагностика окон на синтетике, верхние окна от правила."""
    result = sheet.model_copy(deep=True)
    for a, b in zip(result.facades, rule.facades, strict=True):
        a.elements = [e for e in a.elements if not upper(e)]
        a.elements.extend(e for e in b.elements if upper(e))
    return result


def upper(e):
    return e.cls == ElementClass.WINDOW and e.floor is not None and e.floor > 1


def compare(case, target, judged, cfg):
    rule = baselines.genplan(case.bare, cfg)
    pred = snap(judged.sheet, cfg.checks) if judged.sheet else None
    row = dict(id=case.sample, mode=case.mode, rule=measures(target, rule, cfg),
               learned=measures(target, pred, cfg), error=judged.error)
    if case.mode == Mode.WITH_OPENINGS and case.sample.startswith("r1-"):
        hybrid = combined(pred, rule) if pred else None
        row["hybrid"] = measures(target, hybrid, cfg)
    return row


def inference(items, model, cfg):
    cases = []
    prompts = []
    for name, mode, target in items:
        bare = evaluate._as_input(target, mode)
        ids = model.prompt(bare, mode, cfg).ids
        cases.append(evaluate.Case(name, mode, ids, [], bare))
        prompts.append(sampling.Prompt(ids, constraints.guard(bare, mode, model.vocab, cfg)))
    torch.manual_seed(0)
    answers = sampling.answer_all(model.sampler, prompts, cfg.models.layout, 8)
    rows = []
    for c, ids, (_, _, target) in zip(cases, answers, items, strict=True):
        j = evaluate.judge(ids, c, model.words, cfg)
        rows.append(dict(compare(c, target, j, cfg), answer=ids))
    return rows


def resume(path, items, digest):
    existing = json.loads(path.read_text())
    rows = existing["rows"]
    keys = [(r["id"], r["mode"]) for r in rows]
    if existing["sha"] != digest or keys != [(n, m) for n, m, _ in items[:len(rows)]]:
        raise ValueError("изменились входы или веса")
    if len(rows) < len(items) and len(rows) % 8:
        raise ValueError("неполный пакет")
    return rows


def run(root, out, group, weights):
    out.mkdir(parents=True, exist_ok=True)
    samples = examples(root, out, group)
    cfg = config.load()
    items = [(k, mode, target) for name, s in samples.items()
             for k, target in parts.records(name, s.sheet) for mode in Mode]
    print(group, list(samples), len(items), flush=True)
    if not items:
        raise ValueError("нет домов для проверки")
    for arm, path in zip(("initial", "adapted"), weights, strict=True):
        model = Layout(path, cfg.models.layout)
        start = time.monotonic()
        result = dict(sha=hashlib.sha256(path.read_bytes()).hexdigest(), ids=list(samples), rows=[])
        saved = out/f"{arm}.json"
        if saved.exists():
            result["rows"] = resume(saved, items, result["sha"])
        for i in range(len(result["rows"]), len(items), 8):
            result["rows"].extend(inference(items[i:i+8], model, cfg))
            print(arm, len(result["rows"]), round(time.monotonic()-start, 1), flush=True)
            part = saved.with_suffix(".part")
            part.write_text(json.dumps(result, ensure_ascii=False))
            part.replace(saved)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], list(map(Path, sys.argv[4:])))

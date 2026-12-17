"""Одна строка GPT на фиксированных входах dev82. --axes добавляет опыт и контроли gf#717."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import facadebench
from genfacade import baselines, config, pipeline
from genfacade.metrics import opening_matches, realtest
from genfacade.schema import ElementClass, FacadeSheet, Mode, Split
from genfacade.train import tokens
from tools import dev_axes, dev_targets, manual_training


def task(walls, mode):
    brief = facadebench.task_from_sheet(walls.model_dump(mode="json"), mode=mode)
    return facadebench.Task(**brief.model_dump(exclude={"min_windows", "window_floors",
                                                        "floor_edges"}),
                            min_windows=1, window_floors=list(range(1, walls.spec.floors + 1)),
                            floor_edges=walls.spec.floor_levels())


def score(ref, answer, brief):
    cells = opening_matches.house_counts(ref, answer)
    tp, fp, fn = cells[ElementClass.WINDOW][opening_matches.Threshold.LOOSE]
    passed = False
    if answer is not None:
        report = facadebench.evaluate(answer.model_dump(mode="json"), task=brief, profile="0.2.1")
        passed = report.status is facadebench.Status.PASS
    return dict(tp=tp, fp=fp, fn=fn, passed=passed, refused=answer is None)


def measure(sample, mode, cfg, args):
    walls = tokens.bare(tokens.given_sides(sample.sheet, mode))
    brief = task(walls, mode)
    data = json.loads((args.out / mode / f"{sample.id}.json").read_bytes())
    gpt = None if realtest.REFUSED in data else FacadeSheet.model_validate(data)
    answers = {"gpt": gpt}
    reason = data.get(realtest.REFUSED)
    if args.axes:
        plan = baselines.genplan(walls, cfg)
        answers.update(genplan=plan, grid=dev_axes.grid(plan, mode), axes=None, unranked=None,
                       historical=dev_axes.grid(plan, mode, historical=True))
        if gpt is not None:
            no_hints = gpt.model_copy(deep=True)
            for wall in no_hints.facades:
                wall.elements = []
            reason = {}
            for name, hint in (("axes", gpt), ("unranked", no_hints)):
                try:
                    answers[name] = dev_axes.select(plan, mode, hint, cfg)
                except dev_axes.Exhausted as error:
                    reason[name] = str(error)
    scores = {name: score(sample.sheet, answer, brief) for name, answer in answers.items()}
    return dict(id=sample.id, split=sample.split, mode=mode, scores=scores, refusal=reason)


def summary(rows):
    groups = defaultdict(list)
    for row in rows:
        for name, result in row["scores"].items():
            for split in ("dev", Split.VAL) if row["split"] is Split.VAL else ("dev",):
                groups[row["mode"], name, split].append(result)
    for key, values in groups.items():
        counts = {k: sum(v[k] for v in values) for k in values[0]}
        hits = 2 * counts["tp"]
        print(*key, len(values), round(hits / (hits + counts["fp"] + counts["fn"]), 4), counts)


def predict(samples, cfg, args):
    settings = next(iter(realtest._layouts(cfg, {"dev": args.checkpoint}).values()))
    model = pipeline.trained_model(settings.models.layout)
    args.out.mkdir(parents=True, exist_ok=False)
    for mode in Mode:
        given = {s.id: tokens.given_sides(s.sheet, mode) for s in samples}
        realtest.answers(given, mode, settings, args.out / mode, model)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--checkpoint", type=Path, help="без весов читать сохранённые ответы")
    parser.add_argument("--axes", action="store_true")
    args = parser.parse_args()
    cfg = config.load()
    samples = [manual_training.link(s)[0] for s in dev_targets.from_markup(cfg)]
    dev_targets.check_inputs(samples)
    if args.checkpoint:
        predict(samples, cfg, args)
    rows = [measure(s, mode, cfg, args) for mode in Mode for s in samples]
    (args.out / "counts.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False))
    summary(rows)


if __name__ == "__main__":
    main()

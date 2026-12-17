"""Собрать проверяемое расширение пилота на train и val, без запуска модели."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from genfacade import config
from genfacade.datasets import store
from genfacade.render.svg import sheet_svg
from genfacade.schema import Sample, Source, Split
from tools import (
    corpus_audit,
    manual_review,
    manual_training,
    pilot_edits,
    pilot_review,
    pilot_tasks,
)


def prepare(sample: Sample, cfg: config.Config):
    paired, missed = manual_training.link(sample)
    tasks = [pilot_tasks._task(paired, kind) for kind in pilot_tasks.TaskKind]
    seen = set()
    for task in tasks:
        pilot_tasks._validate_one(task, {paired.id: paired}, set(), seen)
    original = sheet_svg(paired.sheet, cfg)
    edits = []
    for edit in pilot_edits.operations(paired, cfg):
        sheet = pilot_edits.apply(paired.sheet, edit)
        svg = sheet_svg(sheet, cfg)
        errors = pilot_review._geometry(sheet, svg, cfg)
        if errors or svg == original or not pilot_edits.matches(paired.sheet, sheet, edit):
            raise ValueError(f"{sample.id}: не прошла правка {edit['kind']}, ошибки {errors}")
        edits.append(dict(house_id=sample.id, **edit))
    return dict(sample=paired, tasks=tasks, edits=edits, unmatched=missed)


def _write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False))


def assemble(samples, rows, out, cfg):
    by_id = {s.id: s for s in samples}
    tasks, edits, reviews, strict = [], [], [], []
    for row in rows:
        sample = by_id[row["id"]]
        if sample.split is Split.TEST:
            continue
        variant = row.get("candidate")
        if variant:
            sample = Sample.model_validate(variant["sample"])
        result = prepare(sample, cfg)
        check = variant["checks"] if variant else row["original"]
        if check["review"]:
            raise ValueError(f"{sample.id}: требуется сверка")
        if not result["unmatched"] and not any(row["tokens"]["linked"].values()):
            strict.append(sample.id)
        store.write(result["sample"], out)
        tasks.extend(result["tasks"])
        edits.extend(result["edits"])
        review = dict(row)
        if variant:
            review["candidate"] = {k: v for k, v in variant.items() if k != "sample"}
        reviews.append(review)
    store.write_manifest(out, Source.MANUAL, {"edition": "development gf679"})
    _write(out / "_tasks.json", tasks)
    _write(out / "_edits.json", edits)
    _write(out / "_audit.json", reviews)
    (out / "strict.txt").write_text("".join(f"{key}\n" for key in strict))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cards", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("нужен новый каталог")
    cfg = config.load()
    samples = [s for _, s in corpus_audit._iter_samples(args.archive)]
    rows = manual_review.audit(samples, args.cards, cfg)
    with TemporaryDirectory(dir=args.output.parent) as tmp:
        assemble(samples, rows, Path(tmp), cfg)
        Path(tmp).rename(args.output)


if __name__ == "__main__":
    main()

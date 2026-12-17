"""Экспорт ответов dev для двух режимов. Декодер, привязка и проверка штатные."""

import argparse
import csv
import json
import tomllib
from collections import Counter
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from typing import NamedTuple

from genfacade import config, parts, validate
from genfacade.datasets import manual, store
from genfacade.schema import OPENINGS, Mode, Rule, Sample, Source, Split
from genfacade.snap import snap
from genfacade.train import corpus, tokens
from tools import dev_grid, manual_training, pilot_corrections

GROUPS = Path(__file__).resolve().parents[1] / "docs/data/dev82-v1.csv"


SEARCH = tomllib.loads(Path(__file__).with_suffix(".toml").read_text())


class Result(NamedTuple):
    sample: Sample
    answers: dict
    errors: dict
    seams: list
    unmatched: list

    @property
    def clean(self):
        return not self.unmatched and not any(self.errors.values())


def _groups():
    with GROUPS.open() as stream:
        rows = list(csv.DictReader(stream))
    wanted = {r["id"]: Split(r["split"]) for r in rows}
    if len(wanted) != len(rows) or not wanted or Split.TEST in wanted.values():
        raise ValueError("нарушен исходный список разработки")
    return wanted


def check_inputs(samples):
    wanted = _groups()
    if (len(samples) != len(wanted) or {s.id: s.split for s in samples} != wanted
            or any(s.source is not Source.MANUAL or s.split is Split.TEST for s in samples)):
        raise ValueError("ожидались 82 разных дома разработки с исходным разбиением")


def _counts(sheet):
    return [Counter(e.cls for e in f.elements if e.cls in OPENINGS) for f in sheet.facades]


def readback(unit, mode, answer, cfg):
    walls = tokens.bare(tokens.given_sides(unit, mode))
    restored = snap(tokens.decode(answer, walls, cfg), cfg.checks)
    if _counts(unit) != _counts(restored):
        raise ValueError("изменились классы или количество проёмов")
    errors = validate.errors(validate.validate(restored, cfg.checks))
    return restored, [e.rule for e in errors]


def _pick(unit, mode, cfg):
    initial, original = _original(unit, mode, cfg)
    if not original or Rule.PLAN_OPENING in original:
        return initial, original
    seen, valid = set(), {}
    for target in dev_grid.candidates(unit, cfg):
        answer = tokens.answer(target, mode, cfg)
        if tuple(answer) in seen:
            continue
        seen.add(tuple(answer))
        restored, errors = readback(unit, mode, answer, cfg)
        if errors and set(errors) == {Rule.FINISH}:
            anchored = dev_grid.anchored(target, restored, cfg)
            answer = tokens.answer(anchored, mode, cfg)
            restored, errors = readback(unit, mode, answer, cfg)
        if not errors:
            valid[tuple(answer)] = sum(_ious(unit, mode, restored, cfg))
            if len(valid) >= SEARCH["valid_limit"]:
                break
    if valid:
        return list(max(valid, key=valid.__getitem__)), []
    return initial, original


def project(sample, cfg):
    paired, missed = manual_training.link(sample)
    if missed:
        return _attempt(paired, ([], missed), cfg, _original)
    adjusted, seams = dev_grid.join_seams(paired, cfg)
    if seams and validate.errors(validate.validate(adjusted.sheet, cfg.checks)):
        raise ValueError(f"{sample.id}: после объединения шва лист не прошёл проверку")
    result = _attempt(adjusted, (seams, missed), cfg, _pick)
    if seams and not result.clean:
        return _attempt(paired, ([], missed), cfg, _original)
    return result


def _attempt(sample, details, cfg, choose):
    seams, missed = details
    answers, errors = {}, {}
    for record, unit in parts.records(sample.id, sample.sheet):
        for mode in Mode:
            key = record, mode
            answers[key], errors[key] = choose(unit, mode, cfg)
    return Result(sample, answers, errors, seams, missed)


def _original(unit, mode, cfg):
    answer = tokens.answer(unit, mode, cfg)
    _, errors = readback(unit, mode, answer, cfg)
    return answer, errors


def from_markup(cfg):
    """Фиксированный список разработки. Даже пути к разметкам test не перечисляются."""
    for name, split in _groups().items():
        yield read_home(name, split, cfg)


def read_home(name, split, cfg):
    if split is Split.TEST:
        raise ValueError(f"{name}: тест запрещён")
    path = cfg.data.manual.paths.markup_dir / "stroim" / f"{name}.toml"
    sample, _ = manual.house(manual.read(path), cfg.data.manual)
    if sample.id != name:
        raise ValueError(f"{name}: чужой дом")
    sample = sample.model_copy(update={"split": split})
    if name in pilot_corrections.RECIPES:
        _, sample, _ = pilot_corrections.build(sample, path, cfg)
    return sample


def _ious(unit, mode, restored, cfg):
    """Сравнить рамки тех же проёмов по порядку ответа, без поиска лучшего совпадения."""
    for src, dst in zip(unit.facades, restored.facades, strict=True):
        by_id = {e.id: e for e in dst.elements}
        for index, element in enumerate(tokens.ordered(src, mode, cfg.tokens)):
            if element.cls not in OPENINGS:
                continue
            other = by_id[tokens.name(index)]
            if other.cls is not element.cls:
                raise ValueError("подмена класса проёма")
            a, b = validate._box(element), validate._box(other)
            yield a.intersection(b).area / a.union(b).area


def _rows(result, numbers, cfg):
    for record, unit in parts.records(result.sample.id, result.sample.sheet):
        for mode in Mode:
            answer = result.answers[record, mode]
            sequence = [*tokens.condition(unit, mode, cfg), *answer]
            row = corpus.Row(record, result.sample.split, mode, [numbers[w] for w in sequence])
            restored, errors = readback(unit, mode, answer, cfg)
            ious = list(_ious(unit, mode, restored, cfg))
            detail = dict(record=record, mode=mode, errors=errors, opening_iou=ious,
                          changed=answer != tokens.answer(unit, mode, cfg))
            yield row, detail


def _results(report, path):
    with path.open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "split", "clean", "seams", "unmatched",
                         *[f"{m}_{k}" for m in Mode for k in ("changed", "iou", "errors")]])
        for r in report:
            values = []
            for mode in Mode:
                records = [d for d in r["records"] if d["mode"] == mode]
                ious = [v for d in records for v in d["opening_iou"]]
                errors = [rule for d in records for rule in d["errors"]]
                values.extend([int(any(d["changed"] for d in records)),
                               f"{mean(ious):.6f}" if ious else "", "|".join(errors)])
            writer.writerow([r["id"], r["split"], int(r["clean"]), len(r["seams"]),
                             len(r["unmatched"]), *values])


def _export(samples, out, cfg):
    rows, report = [], []
    words = tokens.vocabulary(cfg)
    numbers = {word: i for i, word in enumerate(words)}
    for sample in samples:
        result = project(sample, cfg)
        store.write(result.sample, out)
        entries = []
        for row, detail in _rows(result, numbers, cfg):
            rows.append(row)
            entries.append(detail)
        report.append(dict(id=sample.id, split=sample.split, clean=result.clean,
                           seams=result.seams, unmatched=result.unmatched, records=entries))
    _results(report, out / "_results.csv")
    source = Source.MANUAL
    store.write_manifest(out, source, {"edition": "dev82 projected gf679"})
    corpus._save_arrays(rows, words, out / source / corpus.ARRAYS)
    manifest = corpus._manifest(rows, {}, cfg) | {"source": source, "projected": True}
    (out / source / corpus.MANIFEST).write_text(json.dumps(manifest, indent=2))
    (out / "_roundtrip.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (out / "strict.txt").write_text("".join(f"{r['id']}\n" for r in report if r["clean"]))


def export(samples, out, cfg):
    check_inputs(samples)
    if out.exists():
        raise FileExistsError(out)
    with TemporaryDirectory(dir=out.parent) as tmp:
        _export(samples, Path(tmp), cfg)
        Path(tmp).rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cfg = config.load()
    export(list(from_markup(cfg)), args.output, cfg)


if __name__ == "__main__":
    main()

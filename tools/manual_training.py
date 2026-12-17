"""Испытание сохранности ручных примеров при записи в формат модели шага 4 (gf#679)."""

from genfacade import parts, validate
from genfacade.config import Config
from genfacade.schema import EPS, FixedField, Mode, Sample, Source, Split
from genfacade.snap import PLAN_CLASS, snap
from genfacade.train import tokens


def _aligned(element, opening):
    return (element.floor == 1 and abs(element.x_m - opening.x_m) < EPS
            and abs(element.w_m - opening.width_m) < EPS)


def _pairs(facade):
    """Только взаимно однозначное совпадение. Гаражные ворота не заменять дверью."""
    for i, opening in enumerate(facade.side.openings):
        hits = [e for e in facade.elements if _aligned(e, opening)
                and e.cls is PLAN_CLASS[opening.kind]]
        yield i, hits[0] if len(hits) == 1 else None


def link(sample: Sample) -> tuple[Sample, list[dict]]:
    if sample.split is Split.TEST or sample.source is not Source.MANUAL:
        raise ValueError(f"{sample.id}: только ручные примеры разработки")
    paired = sample.model_copy(deep=True)
    missed = []
    for facade in paired.sheet.facades:
        pairs = list(_pairs(facade))
        ids = [e.id for _, e in pairs if e is not None]
        for i, obj in pairs:
            if obj is None or ids.count(obj.id) != 1:
                opening = facade.side.openings[i]
                same = [e for e in facade.elements if _aligned(e, opening)]
                missed.append(dict(side=facade.side.index, opening_index=i, kind=opening.kind,
                                   x_m=opening.x_m, width_m=opening.width_m,
                                   actual=same[0].cls if len(same) == 1 else None,
                                   element=same[0].id if len(same) == 1 else None))
            else:
                obj.fixed = [FixedField.X, FixedField.W]
    return paired, missed


def roundtrip(sample: Sample, cfg: Config) -> dict:
    """Пройти путь эталонного ответа тем же декодером и привязкой, что в train.evaluate."""
    if sample.split is Split.TEST:
        raise ValueError(f"{sample.id}: закрытый тест")
    report = {mode: [] for mode in Mode}
    for _, sheet in parts.records(sample.id, sample.sheet):
        for mode in Mode:
            walls = tokens.bare(tokens.given_sides(sheet, mode))
            target = tokens.answer(sheet, mode, cfg)
            rebuilt = snap(tokens.decode(target, walls, cfg), cfg.checks)
            errors = validate.errors(validate.validate(rebuilt, cfg.checks))
            report[mode].extend(error.rule for error in errors)
    return report


def compare(sample: Sample, candidate: dict | None, cfg: Config) -> dict:
    working = Sample.model_validate(candidate["sample"]) if candidate else sample
    paired, missed = link(working)
    original = roundtrip(sample, cfg)
    corrected = roundtrip(working, cfg) if candidate else original
    return dict(original=original, corrected=corrected, linked=roundtrip(paired, cfg),
                unmatched=missed)

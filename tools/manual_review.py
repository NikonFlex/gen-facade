"""Сверка v1.0 с разметкой и отдельные варианты для разработки, gf#679."""

import argparse
import json
from pathlib import Path

from genfacade import config
from genfacade.datasets import manual
from genfacade.render.svg import sheet_svg
from genfacade.schema import Sample, Source, Split
from tools import corpus_audit, manual_training, pilot_corrections, pilot_review, style_probe


def _checks(marks, sample, cfg):
    sheet = sample.sheet
    openings = list(pilot_review._openings(marks, sheet))
    changes = [r for r in openings if r["change"] is not pilot_review.Delta.SAME]
    lost = list(pilot_review._lost_zones(marks, sheet))
    errors = pilot_review._geometry(sheet, sheet_svg(sheet, cfg), cfg)
    return dict(openings=len(openings), changes=changes, lost_zones=lost, errors=errors,
                review=bool(changes or lost or errors))


def _catalog(sample, cards):
    if cards is None or not sample.id.startswith("st-"):
        return None
    path = cards / f"{sample.id[3:]}.json"
    payload = json.loads(path.read_bytes())["payload"]
    if f"st-{payload['id']}" != sample.id:
        raise ValueError(f"{sample.id}: чужая карточка")
    real = payload["realization"]
    code = real["architecturalStyle"]
    return dict(source=path.name, style_code=code, style=style_probe.STYLE_MAP.get(code),
                fields=pilot_review._fields(real, sample.sheet.spec))


def _candidate(sample, path, cfg):
    recipe = pilot_corrections.RECIPES[sample.id]
    adjusted, variant, removed = pilot_corrections.build(sample, path, cfg)
    checks = _checks(adjusted, variant, cfg)
    if checks["review"]:
        raise ValueError(f"{sample.id}: после поправок остались ошибки {checks}")
    return dict(recipe=recipe, set_aside=removed, checks=checks,
                sample=variant.model_dump(mode="json"))


def inspect_house(sample: Sample, path: Path, cards: Path | None, cfg: config.Config):
    marks = manual.read(path)
    rebuilt, _ = manual.house(marks, cfg.data.manual)
    if (sample.source is not Source.MANUAL or rebuilt.id != sample.id
            or rebuilt.sheet != sample.sheet or rebuilt.plan != sample.plan):
        raise ValueError(f"{sample.id}: исходник отличается от сборки")
    row = dict(id=sample.id, split=sample.split, source=path.parent.name,
               original=_checks(marks, sample, cfg), catalog=_catalog(sample, cards))
    if sample.id in pilot_corrections.RECIPES:
        row["candidate"] = _candidate(sample, path, cfg)
    if sample.split is not Split.TEST:
        row["tokens"] = manual_training.compare(sample, row.get("candidate"), cfg)
    return row


def audit(samples: list[Sample], cards: Path | None, cfg: config.Config):
    rules = cfg.data.manual
    paths = sorted(rules.paths.markup_dir.glob("*/*.toml"))
    by_id = {s.id: s for s in samples}
    splits = manual.split_map(paths, rules)
    if len(by_id) != len(samples) or by_id.keys() != splits.keys() or len(splits) != len(paths):
        raise ValueError("состав архива отличается от набора разметок")
    if any(by_id[key].split is not split for key, split in splits.items()):
        raise ValueError("разбиение архива отличается от разметок")
    return [inspect_house(by_id[path.stem], path, cards, cfg) for path in paths]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("corpus", type=Path, help="ZIP или папка ручного выпуска v1.0")
    parser.add_argument("--cards", type=Path, help="папка карточек строим.дом.рф для сверки")
    args = parser.parse_args()
    samples = [s for _, s in corpus_audit._iter_samples(args.corpus)]
    rows = audit(samples, args.cards, config.load())
    print(json.dumps(rows, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

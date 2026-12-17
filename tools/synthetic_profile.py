"""Сравнить отдельный профиль по ручному train с обычной синтетикой на одних seed."""

import argparse
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from genfacade import config
from genfacade.datasets import store
from genfacade.datasets.synthetic import build
from genfacade.render.svg import sheet_svg
from genfacade.schema import ContourKind, ElementClass, RoofKind, Sample, Source, Split
from tools import corpus_audit, pilot_review

PRIOR = 0.1  # сохранить вклад редких вариантов, даже если их нет в малой выборке
# Приближение для окон под скатом и множитель по пробной серии, см. gf#679.
GABLE_SUCCESS = 0.6
DENSITY = 2.25


def _above(sample):
    return any(e.cls is ElementClass.WINDOW and e.y_m + e.h_m > sample.sheet.spec.eaves_m + 0.001
               for wall in sample.sheet.facades for e in wall.elements)


def _normalize(weights):
    total = sum(weights.values())
    return {k: v / total for k, v in weights.items()}


def _balance(styles, rows, observed):
    """Поочерёдно подгонять доли признака и возвращать прежние доли стилей."""
    shares = _normalize({k: s.weight for k, s in styles.items()})
    probs = {name: _normalize(row) for name, row in rows.items()}

    def marginal():
        return {k: sum(shares[n] * row.get(k, 0) for n, row in probs.items())
                for k in dict.fromkeys(k for row in rows.values() for k in row)}

    freq = Counter(observed)
    target = {k: PRIOR * p + (1 - PRIOR) * freq[k] / freq.total() for k, p in marginal().items()}
    for _ in range(20):
        ratio = {k: target[k] / p if p else 1 for k, p in marginal().items()}
        probs = {n: _normalize({k: v * ratio[k] for k, v in row.items()})
                 for n, row in probs.items()}
    return probs


def fit(train: list[Sample], cfg: config.Config) -> config.Config:
    if (not train or len({s.id for s in train}) != len(train)
            or any(s.split is not Split.TRAIN or s.source is not Source.MANUAL for s in train)):
        raise ValueError("нужны разные дома ручного train")
    profile = cfg.model_copy(deep=True)
    styles = profile.styles.styles
    floors = _balance(styles, {k: dict(enumerate(s.floors_weights, 1)) for k, s in styles.items()},
                      (s.sheet.spec.floors for s in train))
    roofs = _balance(styles, {k: s.roof_weights for k, s in styles.items()},
                     (s.sheet.spec.roof.kind for s in train))
    for k, style in styles.items():
        styles[k] = style.model_copy(update={"floors_weights": list(floors[k].values()),
                                              "roof_weights": roofs[k]})
    weights = _normalize(profile.synthetic.contours.weights)
    old = weights[ContourKind.RECT]
    share = sum(len(s.sheet.facades) == 4 for s in train) / len(train)
    rect = PRIOR * old + (1 - PRIOR) * share
    if 0 < old < 1:
        profile.synthetic.contours.weights.update({
            k: rect if k is ContourKind.RECT else v * (1 - rect) / (1 - old)
            for k, v in weights.items()})
    openings = profile.synthetic.openings
    denser = openings.model_copy(update={
        "per_bay_weights": [w * DENSITY**n for n, w in enumerate(openings.per_bay_weights)],
        "blind_long_p": openings.blind_long_p / DENSITY,
        "blind_short_p": openings.blind_short_p / DENSITY})
    profile = profile.model_copy(update={
        "synthetic": profile.synthetic.model_copy(update={"openings": denser})})
    gables = [s for s in train if s.sheet.spec.roof.kind is RoofKind.GABLE]
    if gables:
        rule = profile.synthetic.facade.gable
        # Даже при разрешении окон они должны поместиться под скатом хотя бы на одной стене.
        desired = sum(map(_above, gables)) / len(gables)
        share = min(1.0, PRIOR * rule.share + (1 - PRIOR) * desired / GABLE_SUCCESS)
        facade = profile.synthetic.facade.model_copy(
            update={"gable": rule.model_copy(update={"share": share})})
        return profile.model_copy(update={
            "synthetic": profile.synthetic.model_copy(update={"facade": facade})})
    return profile


def describe(houses):
    return dict(count=len(houses), floors=Counter(s.sheet.spec.floors for s in houses),
                roofs=Counter(s.sheet.spec.roof.kind for s in houses),
                complex=sum(len(s.sheet.facades) > 4 for s in houses),
                above=sum(map(_above, houses)),
                windows=sum(e.cls is ElementClass.WINDOW for s in houses
                            for f in s.sheet.facades for e in f.elements))


def _generate(train, cfg, profile, seeds, out):
    report = dict(train=describe(train), ids=sorted(s.id for s in train), rejected={})
    pairs = []
    for seed in seeds:
        pair = [build.sample(seed, rules) for rules in (cfg, profile)]
        errors = {}
        for name, s in zip(("default", "profile"), pair, strict=True):
            issues = pilot_review._geometry(s.sheet, sheet_svg(s.sheet, cfg), cfg)
            if issues:
                errors[name] = issues
        if errors:
            report["rejected"][seed] = errors
            continue
        pairs.append(pair)
        store.write(pair[1], out)
    for i, name in enumerate(("default", "profile")):
        report[name] = describe([pair[i] for pair in pairs])
    report["seeds"] = list(seeds)
    report["by_split"] = Counter(pair[1].split for pair in pairs)
    if pairs:
        store.write_manifest(out, Source.SYNTHETIC, {"edition": "development gf679"})
    (out / "_comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def compare(train, cfg, seeds, out):
    profile = fit(train, cfg)
    seeds = list(seeds)
    if not seeds or min(seeds) < 0 or len(set(seeds)) != len(seeds):
        raise ValueError("нужны разные неотрицательные seed")
    if out.exists():
        raise FileExistsError(out)
    with TemporaryDirectory(dir=out.parent) as tmp:
        report = _generate(train, cfg, profile, seeds, Path(tmp))
        Path(tmp).rename(out)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("manual", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", type=int, default=850000)
    parser.add_argument("--count", type=int, default=500)
    args = parser.parse_args()
    if args.count < 1 or args.start < 0:
        parser.error("нужен непустой диапазон неотрицательных seed")
    samples = [s for _, s in corpus_audit._iter_samples(args.manual)]
    if len({s.id for s in samples}) != len(samples):
        parser.error("повтор ID дома в исходных данных")
    train = [s for s in samples if s.split is Split.TRAIN]
    compare(train, config.load(), range(args.start, args.start + args.count), args.output)


if __name__ == "__main__":
    main()

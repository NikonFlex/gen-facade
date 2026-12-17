"""Парное предобучение gf#717. Оба плеча дообучаются на одних чистых целях v2."""

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from genfacade import config, parts
from genfacade.datasets.synthetic import build
from genfacade.render.svg import sheet_svg
from genfacade.schema import Mode, Source, Split
from genfacade.train import corpus, tokens
from tools import dev_targets, pilot_review, synthetic_profile

ARMS = ("default", "profile")


def require_home():
    if os.getenv("RUNNER_NAME") != "home-3060" or os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Обучение только в GitHub Actions на home-3060")


def _synthetic(seed, cfg):
    sample = build.sample(seed, cfg)
    if pilot_review._geometry(sample.sheet, sheet_svg(sample.sheet, cfg), cfg):
        return []
    numbers = {word: i for i, word in enumerate(tokens.vocabulary(cfg))}
    return [corpus.Row(name, sample.split, mode,
                       [numbers[t] for t in tokens.encode(unit, mode, cfg)])
            for name, unit in parts.records(sample.id, sample.sheet) for mode in Mode]


def pair(seed, profiles):
    try:
        a, b = (_synthetic(seed, cfg) for cfg in profiles)
    except tokens.TokenError:
        return None
    if not a or len(a) != len(b) or a[0].split != b[0].split:
        return None
    return a, b


def manual(samples, cfg):
    numbers = {word: i for i, word in enumerate(tokens.vocabulary(cfg))}
    rows = []
    clean = set()
    for sample in samples:
        result = dev_targets.project(sample, cfg)
        if result.clean:
            clean.add(sample.id)
            rows.extend(row for row, _ in dev_targets._rows(result, numbers, cfg))
    if clean != set(_strict_ids()):
        raise ValueError("изменился состав чистых целей v2")
    return rows


def _strict_ids():
    import csv

    with dev_targets.GROUPS.with_name("dev82-v2.csv").open() as stream:
        return [r["id"] for r in csv.DictReader(stream) if r["clean"] == "1"]


def generate(profiles, count):
    rows = ([], [])
    generate_pair = partial(pair, profiles=profiles)
    with ProcessPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as pool:
        for seed, result in enumerate(pool.map(generate_pair, range(count), chunksize=32)):
            if result:
                for arm, batch in zip(rows, result, strict=True):
                    arm.extend(batch)
            if seed % 500 == 0:
                print("seed", seed, flush=True)
    return rows


def prepare(root, count):
    cfg = config.load()
    samples = list(dev_targets.from_markup(cfg))
    dev_targets.check_inputs(samples)
    train = [s for s in samples if s.split is Split.TRAIN]
    targets = manual(samples, cfg)
    groups = generate((cfg, synthetic_profile.fit(train, cfg)), count)
    block = max(cfg.train.model.block, *(len(r.ids) for rows in (*groups, targets) for r in rows))
    for arm, synthetic in zip(ARMS, groups, strict=True):
        folder = root / arm
        for source, rows in ((Source.MANUAL, targets), (Source.SYNTHETIC, synthetic)):
            (folder / source).mkdir(parents=True)
            corpus._save_arrays(rows, tokens.vocabulary(cfg), folder / source / corpus.ARRAYS)
            print(arm, source, corpus._manifest(rows, {}, cfg), flush=True)
    return block


def train(folder, block):
    from genfacade.train import fit

    (folder / "data.toml").write_text(f'[paths]\nsamples_dir = "{folder}"\n')
    common = (f"[model]\nblock = {block}\n[probe]\nevery = 0\n[sample]\ncount = 0\n"
              '[fit]\ndevice = "cuda"\nsave_every = 0\n')
    settings = folder / "train.toml"
    settings.write_text(common + "epochs = 24\n")
    fit.run(Source.SYNTHETIC, config.load(folder), folder / "pre")
    settings.write_text(common + 'epochs = 3\nlr = 1e-4\nwarmup_steps = 50\n'
                        f'init = "{folder}/pre/model.pt"\n[fit.mix]\nsynthetic = 1500\n')
    fit.run(Source.MANUAL, config.load(folder), folder / "post")


def main():
    require_home()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root = args.out.resolve()
    block = prepare(root, 10000)
    for arm in ARMS:
        train(root / arm, block)


if __name__ == "__main__":
    main()

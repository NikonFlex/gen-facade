"""python -m tools.final_eval.run PATH/TO/final — только чтение финального архива."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy

from genfacade import config
from genfacade.metrics import realism, wall_features
from genfacade.schema import Mode
from tools.final_eval import aligned, dist, freeze, score


def slices(ids, rows):
    yield "Все", numpy.arange(len(ids))
    yield (
        "common-valid",
        numpy.array(
            [i for i in range(len(ids)) if all(not method[i]["Отказ"] for method in rows.values())]
        ),
    )
    for prefix, name in (("st", "stroim"), ("ffh", "freefarmhouse"), ("sd", "solar-decathlon")):
        yield name, numpy.array([i for i, key in enumerate(ids) if key.startswith(prefix + "-")])


def technical(folder, ids, methods):
    refs = freeze.sheets(folder, "manual", ids)
    rows = {
        k: [score.house(folder, k, i, r) for i, r in zip(ids, refs, strict=True)] for k in methods
    }
    groups = numpy.repeat(numpy.arange(len(ids)), [len(s.facades) for s in refs])
    return rows, groups


def measure(features, groups, a, b, w, v, cfg):
    x, ref = features
    ia, ib = numpy.isin(groups, a), numpy.isin(groups, b)
    ga, gb = groups[ia], groups[ib]
    u = w[:, numpy.searchsorted(a, ga)]
    t = v[:, numpy.searchsorted(b, gb)]
    result = {}
    for count in (17, 23):
        inputs = (x[0][ia, :count], ref[0][ib, :count], ga, gb, u, t)
        result[f"c2st {count}"] = (
            dist.classification(*inputs)
            if numpy.array_equal(a, b)
            else dist.controls(*inputs, cfg.realism, cfg.seed)
        )
        if count == 17 and numpy.array_equal(a, b):
            result["c2st 17 pooled"] = dist.classification(*inputs, pooled=True)
    for j, title in enumerate(("проёмы", "все"), 1):
        fid, kid, sd = dist.masks(x[j][ia], ref[j][ib], u, t, cfg.visual, cfg.seed)
        result["FID " + title] = fid
        result["KID " + title] = kid
        result["σ " + title] = sd
    return result


def blocks(mode, rows, ids, features, groups, cfg):
    def weights(indices, offset=0):
        return dist.resamples(len(indices), cfg.realtest.bootstrap, cfg.seed + offset)

    for name, indices in slices(ids, rows):
        w = weights(indices)
        stats = {}
        for k, records in rows.items():
            print(mode, name, k, flush=True)
            data = score.aggregate([records[i] for i in indices], w)
            data.update(
                measure((features[k], features["manual"]), groups, indices, indices, w, w, cfg)
            )
            stats[k] = data
        yield mode, name, len(indices), stats
    a, b = map(
        numpy.sort, numpy.array_split(numpy.random.default_rng(cfg.seed).permutation(len(ids)), 2)
    )
    yield (
        mode,
        "half-a / half-b",
        len(a),
        {
            title: measure(
                (features[k], features["manual"]), groups, a, b, weights(a), weights(b, 1), cfg
            )
            for k, title in (("manual", "real-half"), ("random", "random half"))
        },
    )


def geometry(sheets, cfg):
    """corner_mismatch одинаков для всех стен дома, вычисляем один раз."""
    names = cfg.features.copy()
    index = names.index("corner_mismatch")
    names.pop(index)
    rows = realism.walls(sheets, cfg.model_copy(update={"features": names}))
    corners = [
        wall_features.corner_mismatch(wall_features.Wall(s.facades[0], s, cfg)) for s in sheets
    ]
    return numpy.insert(
        rows, index, numpy.repeat(corners, [len(s.facades) for s in sheets]), axis=1
    )


def evaluate(root, cache):
    manifest = freeze.verify(root)
    ids = sorted(manifest["inputs"])
    settings = manifest["config"]["metrics"]
    settings["visual"]["kid_subset"] = config.load().metrics.visual.kid_subset
    cfg = config.Metrics.model_validate(settings)
    features = {mode: {} for mode in Mode}
    for mode, k, openings, x in aligned.encode(root, manifest, cfg.visual, cache):
        if openings:
            sheets = freeze.sheets(root / mode, k, ids)
            features[mode][k] = [geometry(sheets, cfg.realism)]
        features[mode][k].append(x)
    for mode in reversed(Mode):
        rows, groups = technical(root / mode, ids, manifest["methods"])
        yield from blocks(mode, rows, ids, features[mode], groups, cfg)


def main():
    from tools.final_eval import docs

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--cache", type=Path, help="Локальный кэш Inception для повторных расчётов")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        docs.publish(
            list(evaluate(args.archive, args.cache or Path(temp))), Path("docs"), args.archive
        )


if __name__ == "__main__":
    main()

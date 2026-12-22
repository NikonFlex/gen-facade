"""Reconstruct ordered window rows from two rasters and the original openings."""

import json
import math
from collections import defaultdict

import numpy
import torch

from tools.hybrid.gf812 import critic
from tools.hybrid.gf814 import search


def choose(line, method):
    line.sort(key=lambda item: item[0])
    options = [item[2] for item in line]
    scores = [item[3][method] for item in line]
    for (_, i, pairs, _), j in zip(line, search.align(options, scores), strict=True):
        yield i, pairs[j].tolist()


@torch.inference_mode()
def recover(net, wall, images):
    openings = wall["before"]
    lines = defaultdict(list)
    for i, pairs, x in search.scan(wall, images):
        window = openings[i]
        level = math.floor((window["b"] + 1e-7) / wall["config"]["level"])
        scores = net(torch.from_numpy(x)).flatten().numpy()
        travel = numpy.max(numpy.abs(pairs - search.edges(window)), axis=1)
        if not numpy.all(numpy.isfinite(scores)):
            raise ValueError("invalid score")
        methods = dict(
            net=scores,
            template=search.template(x),
            local=numpy.where(travel <= 30, scores, -numpy.inf),
        )
        lines[level].append((window["u"], i, pairs, methods))
    result = {key: [None] * len(openings) for key in ("net", "template", "local")}
    for line in lines.values():
        for key, positions in result.items():
            for i, pair in choose(line, key):
                positions[i] = pair
    return result


def infer(net, docs):
    results = []
    for key, wall, _, images in search.examples(docs):
        metadata = {k: wall[k] for k in ("before", "wall", "config")}
        results.append(dict(key=key, **recover(net, metadata, images)))
    return results


def main():
    torch.set_num_threads(1)
    if (
        critic.digest(search.WEIGHTS)
        != json.loads((search.ROOT / "fit.json").read_text())["sha256"]
    ):
        raise ValueError("model changed")
    net = search.network()
    net.load_state_dict(torch.load(search.WEIGHTS, weights_only=True, map_location="cpu"))
    net.eval()
    seen = search.read(critic.TRAIN, 96) + search.read(critic.DEV, 24)
    for split, count in [(critic.HOLD, 48), (critic.REPLAY, 49)]:
        docs = search.read(split, count)
        seen.extend(docs)
        critic.guard(seen)
        results = infer(net, docs)
        path = search.ROOT / f"{split}-predictions.json"
        path.with_suffix(".tmp").write_text(json.dumps(results, allow_nan=False))
        path.with_suffix(".tmp").replace(path)
        print(split, len(results), flush=True)


if __name__ == "__main__":
    main()

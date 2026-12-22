"""Blind elevation measurements on every altered wall selected by the graph."""

import json
import sys

import numpy
import torch

from tools.hybrid.gf814 import search
from tools.hybrid.gf816 import experiment, sight, summary
from tools.hybrid.gf817.experiment import ROOT


def jamb(before, after, window, position):
    """Match the original central strip at one jamb over +/- 70 cm."""
    scale = 100 / search.CM_PER_PIXEL
    x = search.PAD + round(position * scale)
    y = len(before) - search.PAD - round((window["b"] + window["t"]) / 2 * scale)
    h = max(3, round((window["t"] - window["b"]) * 0.13 * scale))
    if before.shape != after.shape or x < 6 or y < h:
        raise ValueError("Invalid image or edge")
    reference = before[y - h : y + h, x - 6 : x + 6]
    scores = []
    for cm in range(-70, 71, 5):
        j = x + round(cm / search.CM_PER_PIXEL)
        if j >= 6 and j + 6 <= after.shape[1]:
            patch = after[y - h : y + h, j - 6 : j + 6]
            scores.append((numpy.abs(patch - reference).mean(), abs(cm), cm))
    return min(scores)[2]


def read_frames(house):
    frames = json.loads((ROOT / "images" / f"{house}.json").read_text())
    extra = ROOT / "followup" / f"{house}.json"
    if extra.exists():
        other = json.loads(extra.read_text())
        for key, values in other.items():
            frames[key].update(values)
    return frames


def observe(jobs):
    vertical, horizontal = [], []
    for house in sorted({job["id"] for job in jobs}):
        doc = json.loads((ROOT / "test" / f"{house}.json").read_text())
        frames = read_frames(house)
        picks = {j["methods"]["graph"]["pick"] for j in jobs if j["id"] == house}
        for action in doc["actions"]:
            code = action["code"]
            if code not in picks:
                continue
            for key, image in frames["shots"][str(code)].items():
                source = frames["walls"][key]
                left = search.load_image(source["left"], source["box"])
                right = search.load_image(image, source["box"])
                for node in doc["nodes"]:
                    if node["wall"] != int(key):
                        continue
                    idx = node["index"]
                    tag = dict(id=house, code=code, wall=int(key), index=idx)
                    u, b, t, width = action["x"]["coords"][int(key)][idx]
                    for field, value in (("t", t), ("b", b)):
                        features = sight.strips(left, right, node, field)
                        delta = round(100 * (value - node[field]), 6)
                        vertical.append((features, dict(tag, field=field, truth=delta)))
                    for field, sign in (("left", -1), ("right", 1)):
                        old = node["u"] + sign * node["width"] / 2
                        prediction = jamb(left, right, node, old)
                        delta = round(100 * (u + sign * width / 2 - old), 6)
                        horizontal.append(
                            dict(tag, field=field, truth=delta, prediction=prediction)
                        )
    return vertical, horizontal


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    if experiment.digest(sight.WEIGHTS) != json.loads(sight.INFO.read_text())["digest"]:
        raise ValueError("Wrong vision checkpoint")
    weights = torch.load(sight.WEIGHTS, weights_only=True, map_location="cpu")
    jobs = json.loads((ROOT / "jobs.json").read_text())
    extra = "--screened" in sys.argv
    if extra:
        jobs = json.loads((ROOT / "screened.json").read_text())["jobs"]
        for job in jobs:
            job["methods"]["graph"] = job["methods"]["extended_graph"]
    vertical, horizontal = observe(jobs)
    x = torch.from_numpy(numpy.stack([v for v, _ in vertical]))
    net = sight.make(x.shape[-1])
    net.load_state_dict(weights["state"])
    votes = net.eval()((x - weights["mean"]) / weights["scale"]).squeeze(-1).argmax(1)
    rows = [
        dict(tag, prediction=int(sight.SHIFTS[j]), template=int(sight.SHIFTS[k]))
        for (_, tag), j, k in zip(vertical, votes, x[:, :, 0].argmin(1), strict=True)
    ]
    report = summary.visual(jobs, rows)
    for name, group in (("jambs", horizontal), ("shifted", [r for r in horizontal if r["truth"]])):
        report[name] = dict(n=len(group), exact=sum(r["prediction"] == r["truth"] for r in group))
    path = ROOT / ("more-vision.json" if extra else "vision.json")
    experiment.write(path, dict(report=report, rows=rows + horizontal))
    print(report)


if __name__ == "__main__":
    main()

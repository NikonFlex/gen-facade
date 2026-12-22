"""Learn a second decision after a local window rejection."""

import json
import random
from pathlib import Path

import torch

from tools.hybrid.gf88 import network, policy

ROOT = Path("outputs/gf89")
CHECKPOINT = ROOT / "repair.pt"
NUM_DETAILS = 9
MASKED = "plain"


def shortage(x, note):
    """Remaining deficit in cm on the *reported* opening(s) only."""
    row = x["coords"][note["wall"] - 1]
    u, b, t, w = row[note["openings"][-1] - 1]
    left, right = u - w / 2, note["length"] - u - w / 2
    mode = note["mode"]
    limit = note["limitCm"]
    match mode:
        case "edge":
            available = min(left, right)
        case "left":
            available = left
        case "right":
            available = right
        case "above":
            available = note["ceiling"] - t
        case "gap":
            v, _, _, width = row[note["openings"][0] - 1]
            available = abs(v - u) - (width + w) / 2
        case "tall":
            available, limit = note["ratio"] * w, 100 * (t - b)
        case "short":
            available, limit = t - b, 100 * note["ratio"] * w
        case _:
            raise ValueError(mode)
    return max(0, round(limit - 100 * available, 7))


def known(history):
    return {n["key"]: n for _, _, t in history for n in t.get("notes", [])}


def details(x, history):
    notes = list(known(history).values())
    if not notes:
        return [0] * NUM_DETAILS
    remaining = [shortage(x, n) for n in notes]
    return [
        len(notes),
        sum(d > 0 for d in remaining),
        max(remaining),
        sum(remaining),
        max(n["shortCm"] for n in notes),
        *[
            int(any(n["mode"] in modes for n in notes))
            for modes in (("above",), ("left", "right", "edge"), ("gap",), ("tall", "short"))
        ],
    ]


def examples(rows):
    rng = random.Random(7829)  # noqa: S311
    inputs, labels = [], []
    for row in rows:
        base = row["base"]
        options = {a["code"]: (a["x"], a["result"]) for a in row["actions"]}
        for code, (_, result) in options.items():
            if not result.get("notes"):
                continue
            for target in policy.TARGETS:
                tail = rng.sample(sorted(options.keys() - {code}), 2)
                history = []
                for action in [code, *tail]:
                    history.append((action, *options[action]))
                    best = network.state(base, history, target)
                    for k, (x, t) in options.items():
                        if k in {v[0] for v in history}:
                            continue
                        inputs.append(
                            network.features(base, x, target, history) + details(x, history)
                        )
                        labels.append(network.targets(base, target, t, best))
    return torch.tensor(inputs), torch.tensor(labels)


def load(prefix, start, end):
    rows = []
    for i in range(start, end + 1):
        hid = f"{prefix}-h{i:02}"
        row = json.loads((ROOT / "rows" / (hid + ".json")).read_text())
        if row["id"] != hid:
            raise ValueError(hid)
        rows.append(row)
    return rows


def train():
    if CHECKPOINT.exists():
        raise FileExistsError(CHECKPOINT)
    torch.set_num_threads(1)
    train_rows = load(441, 1, 48) + load(451, 1, 48)
    dev = load(471, 1, 24)
    if len({r["key"] for r in train_rows + dev}) != 120:
        raise ValueError("Shared outline")
    x, y = examples(train_rows)
    valid, truth = examples(dev)
    mean, scale = x.mean(dim=0), x.std(dim=0).clamp(min=1e-4)
    archive = dict(mean=mean, scale=scale)
    meta = dict(train=len(x), dev=len(valid))
    for mode, mask in [(MASKED, True), ("detail", False)]:
        a, b = (x - mean) / scale, (valid - mean) / scale
        if mask:
            a[:, -NUM_DETAILS:] = 0
            b[:, -NUM_DETAILS:] = 0
        fitted = [network.fit(seed, a, y, b, truth) for seed in network.SEEDS]
        archive[mode] = [p for p, _ in fitted]
        meta[mode] = [m for _, m in fitted]
    torch.save(archive, CHECKPOINT)
    (ROOT / "training.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(meta)


def controller(first, mode):
    archive = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    nets = []
    for weights in archive[mode]:
        net = network.model(len(archive["mean"]))
        net.load_state_dict(weights)
        nets.append(net.eval())

    @torch.inference_mode()
    def choose(base, menu, target, history):
        if not known(history):
            return first(base, menu, target, history)
        features = [
            network.features(base, x, target, history) + details(x, history) for x in menu.values()
        ]
        z = ((torch.tensor(features) - archive["mean"]) / archive["scale"]).clamp(-8, 8)
        if mode == MASKED:
            z[:, -NUM_DETAILS:] = 0
        ok, hit, gain, quality = torch.stack([net(z).sigmoid() for net in nets]).mean(0).T
        full = network.state(base, history, target).s >= 100
        scores = quality if full else gain + 0.10 * hit + 0.02 * ok
        return list(menu)[scores.argmax().item()]

    return choose


if __name__ == "__main__":
    train()

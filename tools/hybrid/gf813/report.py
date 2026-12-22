"""Frozen GF8.13 evaluation by row. Disagreements are for visual review only."""

import collections
import json

import numpy
import torch

from tools.hybrid.gf812 import critic
from tools.hybrid.gf813 import rhythm


def advice(row, cut):
    if any(row[k] is None for k in critic.METHODS):
        return "review"
    flags = []
    for k in critic.METHODS:
        values = numpy.array(row[k])
        if values.shape != (2,) or not numpy.isfinite(values).all():
            raise ValueError("invalid signal")
        flags.append(values >= cut[k])
    if not numpy.array_equal(*flags):
        return "review"
    return "alarm" if flags[0].any() else "quiet"


def measure(truth, pred, limits):
    stats = {
        k: critic.counts(truth[:, j] >= rhythm.LIMIT, pred[:, j], limits[j])
        for j, k in enumerate(rhythm.RULES)
    }
    signal = (pred >= limits).any(axis=1)
    peak = truth.max(axis=1)
    stats.update(
        either=critic.counts(peak >= rhythm.LIMIT, signal, 1),
        missed_any_growth=int(((peak > 0) & ~signal).sum()),
        alerts_small=int(((peak > 0) & (peak < rhythm.LIMIT) & signal).sum()),
        alerts_stable=int(((peak <= 0) & signal).sum()),
        mae_cm=numpy.abs(truth - pred).mean(axis=0).tolist(),
    )
    return stats


def method_stats(rows, k, limits):
    valid = [r for r in rows if r[k] is not None]
    rejected = [r for r in rows if r[k] is None]
    result = dict(
        abstained=len(rejected),
        positive_abstained=sum(max(r["truth"]) >= rhythm.LIMIT for r in rejected),
    )
    if not valid:
        return result
    truth = numpy.array([r["truth"] for r in valid])
    pred = numpy.array([r[k] for r in valid])
    result.update(measure(truth, pred, limits))
    missed = (truth.max(axis=1) >= rhythm.LIMIT) & ~(pred >= limits).any(axis=1)
    result["missed_houses"] = sorted({r["id"] for i, r in enumerate(valid) if missed[i]})
    return result


def score(rows, cut):
    if not rows:
        return {"n": 0}
    truth = numpy.array([r["truth"] for r in rows])
    peak = truth.max(axis=1)
    stats = dict(
        n=len(rows),
        houses=len({r["id"] for r in rows}),
        small=int(((peak > 0) & (peak < rhythm.LIMIT)).sum()),
        any_growth=int((peak > 0).sum()),
        decisions=collections.Counter(advice(r, cut) for r in rows),
    )
    for k in critic.METHODS:
        stats[k] = method_stats(rows, k, cut[k])
    return stats


def evaluate(rows, cut):
    out = score(rows, cut)
    out["groups"] = {
        name: score([r for r in rows if r["name"] == name], cut)
        for name in sorted({r["name"] for r in rows})
    }
    for r in rows:
        r["advice"] = advice(r, cut)
    return out


def main():
    torch.set_num_threads(2)
    root = rhythm.ROOT
    fit = json.loads((root / "fit.json").read_text())
    if fit["sha256"] != critic.digest(rhythm.WEIGHTS):
        raise ValueError("weights changed")
    net = critic.network()
    net.load_state_dict(torch.load(rhythm.WEIGHTS, weights_only=True))
    counts = {critic.TRAIN: 96, critic.DEV: 24, critic.HOLD: 48, rhythm.MENU: 125}
    docs = rhythm.read(counts)
    if collections.Counter(v["split"] for v in docs) != counts:
        raise ValueError("incomplete sample")
    seen = set().union(*(rhythm.pack(docs, k)[3] for k in [critic.TRAIN, critic.DEV]))
    results = dict(fit=fit)
    for split in [critic.HOLD, rhythm.MENU]:
        data = rhythm.pack(docs, split)
        rows = rhythm.predict(net, data)
        out = evaluate(rows, fit["thresholds"])
        out.update(inventory=data[2], overlap=len(data[3] & seen))
        results[split] = out
        print(split, out["n"], out["houses"], out["decisions"])
        (root / (split + "-predictions.json")).write_text(json.dumps(rows, indent=2))
    (root / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

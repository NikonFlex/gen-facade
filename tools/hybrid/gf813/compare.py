"""Additional experiment, preserving the original two-method results."""

import json

import torch

from tools.hybrid.gf812 import critic
from tools.hybrid.gf813 import match, report, rhythm

ROOT = rhythm.ROOT


def assess(data, models, limits, split):
    net, base = models
    rows = rhythm.predict(base, data)
    result = report.evaluate(rows, limits)
    if split != match.TRANSFER:
        original = json.loads((ROOT / (split + "-predictions.json")).read_text())
        if rows != original:
            raise ValueError(f"{split} predictions changed")
    match.apply(net, base, data)
    result["match"] = report.method_stats(rows, "match", limits["match"])
    common = [r for r in rows if all(r[k] is not None for k in limits)]
    result["common"] = {k: report.method_stats(common, k, limits[k]) for k in limits}
    result["large"] = sum(max(map(abs, r["target"])) > int(max(match.SHIFTS)) for r in rows)
    result["inventory"] = data[2]
    (ROOT / (split + "-comparison.json")).write_text(json.dumps(rows, indent=2))
    return result


def compare():
    torch.set_num_threads(2)
    cfg = json.loads((ROOT / "match.json").read_text())
    if cfg["sha256"] != critic.digest(match.MODEL):
        raise ValueError("matcher changed")
    limits = json.loads((ROOT / "fit.json").read_text())["thresholds"]
    limits["match"] = cfg["thresholds"]
    net = match.model()
    net.load_state_dict(torch.load(match.MODEL, weights_only=True))
    models = (net, match.base_net())
    splits = (critic.TRAIN, critic.DEV, critic.HOLD, rhythm.MENU, match.TRANSFER)
    docs = rhythm.read(splits)
    known = set().union(*(rhythm.pack(docs, s)[3] for s in splits[:2]))
    summary = dict(thresholds=limits)
    for split, total in zip(splits[2:], (48, 125, 48), strict=True):
        data = rhythm.pack(docs, split)
        if data[2]["total"] != total:
            raise ValueError("incomplete " + split)
        summary[split] = assess(data, models, limits, split)
        summary[split]["overlap"] = len(known & data[3])
    (ROOT / "comparison.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    compare()

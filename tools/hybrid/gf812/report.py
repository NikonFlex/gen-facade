"""Evaluate saved predictions by example and by original GF8.11 facade."""

import collections
import hashlib
import json

import numpy
import torch

from tools.hybrid.gf812 import critic

ROOT = critic.ROOT
LINE = "line"


def signal(row, method):
    a, b = row[method]
    return abs(a - b)


def by_facade(docs, rows, thresholds):
    unavailable, truth = [], []
    scores = {k: [] for k in thresholds}
    for doc in docs:
        pairs = [r for r in rows if r["id"] == doc["id"]]
        if not pairs:
            unavailable.append(doc["id"])
            continue
        truth.append(any(r["truth"] for r in pairs))
        if truth[-1] != (doc["group"] == LINE):
            raise ValueError(f"GF8.11 mismatch {doc['id']}")
        for k in scores:
            scores[k].append(max(signal(r, k) for r in pairs))
    return dict(
        unavailable=unavailable,
        **{k: critic.counts(truth, v, thresholds[k]) for k, v in scores.items()},
    )


def summary(rows, thresholds):
    result = dict(n=len(rows), houses=len({r["id"] for r in rows}))
    truth = [r["truth"] for r in rows]
    for k, t in thresholds.items():
        stats = critic.counts(truth, [signal(r, k) for r in rows], t)
        errors = [abs(x - y) for r in rows for x, y in zip(r[k], r["target"], strict=True)]
        stats["mae_cm"] = float(numpy.mean(errors)) if errors else None
        stats["errors_by_house"] = sorted(
            {r["id"] for r in rows if (signal(r, k) >= t) != r["truth"]}
        )
        result[k] = stats
    return result


def inventory(docs):
    reasons = collections.Counter(
        r["skip"] for d in docs for s in d["samples"] for r in s["rows"] if "skip" in r
    )
    return dict(
        total=len(docs), unavailable=[d["id"] for d in docs if not d["samples"]], skip=reasons
    )


def signatures(images):
    pairs = images.reshape(-1, 2, 2, critic.SIZE, critic.SIZE)
    return {hashlib.sha256(v.tobytes()).digest() for v in pairs}


def evaluate(docs, net, split, known):
    rows, frames = critic.dataset(docs, split)
    estimates = critic.predictions(net, frames)
    for i, r in enumerate(rows):
        r["truth"] = signal(r, "target") >= 10
        for k, v in estimates.items():
            r[k] = v[i].tolist()
    overlap = len(signatures(frames) & known)
    return rows, overlap


def run():
    torch.set_num_threads(2)
    cfg = json.loads((ROOT / "fit.json").read_text())
    if cfg["sha256"] != critic.digest(critic.WEIGHTS):
        raise ValueError("weights changed")
    net = critic.network()
    net.load_state_dict(torch.load(critic.WEIGHTS, weights_only=True))
    splits = (critic.TRAIN, critic.DEV, critic.HOLD, critic.REPLAY)
    docs = critic.docs_for(splits)
    parts = {s: [d for d in docs if d["split"] == s] for s in splits}
    if list(map(len, parts.values())) != [96, 24, 24, 15]:
        raise ValueError("unexpected coverage")
    known = set().union(*(signatures(critic.dataset(docs, s)[1]) for s in splits[:2]))
    hold, common = evaluate(docs, net, critic.HOLD, known)
    replay, old = evaluate(docs, net, critic.REPLAY, known)
    main = [r for r in hold if not r["name"].startswith("joint")]
    joint = [r for r in hold if r["name"].startswith("joint")]
    t = cfg["thresholds"]
    results = dict(
        fit=cfg,
        inventory={s: inventory(ds) for s, ds in parts.items()},
        duplicates=dict(hold=common, replay=old),
        main=summary(main, t),
        joint=summary(joint, t),
        replay=by_facade(parts[critic.REPLAY], replay, t),
        groups={
            n: summary([r for r in hold if r["name"] == n], t)
            for n in sorted({r["name"] for r in hold})
        },
    )
    (ROOT / "predictions.json").write_text(json.dumps(hold + replay, indent=2))
    (ROOT / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print({k: results[k] for k in ["main", "joint", "replay", "duplicates"]})


if __name__ == "__main__":
    run()

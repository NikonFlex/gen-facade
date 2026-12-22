"""Post-hoc identity control on other walls from the simulator menu."""

import collections
import json

import numpy
import torch

from tools.hybrid.gf812 import critic, report


def identity_rule(raw, frames):
    same = numpy.all(frames[:, 0] == frames[:, 1], axis=(1, 2))
    return numpy.where(same.reshape(raw.shape), 0, raw)


def advice(gaps, thresholds):
    if not all(numpy.isfinite(gaps[k]) and gaps[k] >= 0 for k in critic.METHODS):
        raise ValueError("invalid displacement")
    signals = [gaps[k] >= thresholds[k] for k in critic.METHODS]
    if all(signals):
        return "break"
    return "review" if any(signals) else "quiet"


def review(net, frames, thresholds):
    estimates = critic.predictions(net, frames)
    estimates["stable"] = identity_rule(estimates["cnn"], frames)
    return {key: critic.gap(v) for key, v in estimates.items() if key in thresholds}


def walls(rows, gaps):
    groups = collections.defaultdict(list)
    for i, r in enumerate(rows):
        groups[r["id"], r["name"], r["wall"]].append(i)
    for (house, name, wall), ids in groups.items():
        values = {k: float(max(v[i] for i in ids)) for k, v in gaps.items()}
        actual = max(report.signal(rows[i], "target") for i in ids)
        yield dict(id=house, name=name, wall=wall, actual=actual, **values)


def score(examples, thresholds):
    truth = [r["actual"] >= 10 for r in examples]
    summary = {}
    for k, t in thresholds.items():
        scores = [r[k] for r in examples]
        errors = [r for r in examples if (r[k] >= t) != (r["actual"] >= 10)]
        summary[k] = dict(
            **critic.counts(truth, scores, t),
            houses_with_errors=len({r["id"] for r in errors}),
            small=sum(0 < r["actual"] < 10 for r in errors),
        )
    return summary


def collect(docs, net, thresholds, split):
    rows, frames = critic.dataset(docs, split)
    gaps = review(net, frames, thresholds)
    data = list(walls(rows, gaps))
    for row in data:
        row["advice"] = advice(row, thresholds)
    return dict(
        n=len(data),
        decisions=collections.Counter(r["advice"] for r in data),
        houses=len({r["id"] for r in data}),
        small=sum(0 < r["actual"] < 10 for r in data),
        metrics=score(data, thresholds),
        examples=data,
    )


def require_menu(docs):
    if sum(d["split"] == "menu" for d in docs) != 112:
        raise ValueError("expected 112 GF8.10 menu files")


def run():
    torch.set_num_threads(2)
    root = critic.ROOT
    docs = critic.docs_for([critic.TRAIN, critic.DEV, critic.HOLD, critic.REPLAY, "menu"])
    require_menu(docs)
    cfg = json.loads((root / "fit.json").read_text())
    if cfg["sha256"] != critic.digest(critic.WEIGHTS):
        raise ValueError("weights changed")
    net = critic.network()
    net.load_state_dict(torch.load(critic.WEIGHTS, weights_only=True))
    t = cfg["thresholds"]
    t["stable"] = t["cnn"]
    result = {s: collect(docs, net, t, s) for s in [critic.REPLAY, "menu"]}
    (root / "audit.json").write_text(json.dumps(result, indent=2))
    for k, v in result.items():
        print(k, {name: x for name, x in v.items() if name != "examples"})


if __name__ == "__main__":
    run()

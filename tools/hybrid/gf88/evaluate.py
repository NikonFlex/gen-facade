"""Held-out replay with paired resampling by house."""

import collections
import functools
import json
import time

import numpy
import torch

from tools.hybrid.gf88 import network, policy


def paired(values):
    if not values or len(values) % len(policy.TARGETS):
        raise ValueError("Incomplete house")
    averages = numpy.array(values).reshape(-1, len(policy.TARGETS)).mean(axis=1)
    draws = numpy.random.default_rng(782).choice(averages, (10_000, len(averages))).mean(axis=1)
    return dict(
        diff=float(averages.mean()),
        low=float(numpy.quantile(draws, 0.025)),
        high=float(numpy.quantile(draws, 0.975)),
        wins=sum(v > policy.EPS for v in values),
        losses=sum(v < -policy.EPS for v in values),
    )


def policies():
    neural = network.controller()

    def static(b, menu, target, history):
        return neural(b, menu, target, [])

    def hybrid(b, menu, target, history):
        act = neural if network.state(b, history, target).s >= 100 else policy.geometry
        return act(b, menu, target, history)

    orders = json.loads(network.META.read_text())["greedy"]
    return dict(
        previous=policy.previous,
        geometry=policy.geometry,
        greedy=policy.fixed(orders),
        neural=neural,
        static=static,
        hybrid=hybrid,
        **{f"seed{s}": functools.partial(neural, member=i) for i, s in enumerate(network.SEEDS)},
    )


def summarize(traces, n):
    steps = [t[n - 1] for t in traces]
    return dict(
        s=sum(t.value.s for t in steps) / len(steps),
        a=sum(t.value.a for t in steps) / len(steps),
        full=sum(t.value.s >= 100 for t in steps),
        both=sum(t.value.s >= 100 and t.value.a >= 100 for t in steps),
        new=sum(t.value.new > 0 for t in steps),
        refusals=sum(bool(t.reason) for path in traces for t in path[:n]),
        retained=sum(t.pick == 0 for t in steps),
    )


def benchmark(rows):
    paths = {}
    results = {}
    timing = {}
    jobs = [(d, t) for d in rows for t in policy.TARGETS]
    for name, act in policies().items():
        start = time.perf_counter()
        paths[name] = [policy.replay(d, t, act) for d, t in jobs]
        timing[name] = time.perf_counter() - start
        results[name] = {str(n): summarize(paths[name], n) for n in (1, 2, 4)}

    def exhaustive(b, m, t, h):
        return min(m)

    ceiling = [policy.replay(d, t, exhaustive, len(d["actions"]))[-1:] for d, t in jobs]
    limits = {k: v for k, v in summarize(ceiling, 1).items() if k != "refusals"}
    pairs = {}
    for name in ("previous", "geometry", "greedy", "static", "hybrid"):
        pairs[name] = {}
        for n in (1, 2, 4):
            pairs[name][str(n)] = {
                metric: paired(
                    [
                        getattr(a[n - 1].value, metric) - getattr(b[n - 1].value, metric)
                        for a, b in zip(paths["neural"], paths[name], strict=True)
                    ]
                )
                for metric in ("s", "a")
            }
    decisions = []
    reasons = collections.Counter()
    for i, (row, target) in enumerate(jobs):
        runs = {}
        for name, traces in paths.items():
            step = traces[i][-1]
            if step.value.s > ceiling[i][0].value.s + policy.EPS:
                raise ValueError("Above ceiling")
            runs[name] = dict(
                steps=[x.code for x in traces[i]], pick=step.pick, **step.value._asdict()
            )
        reasons.update(t.reason for t in paths["neural"][i] if t.reason)
        decisions.append(dict(house=row["id"], target=target, runs=runs, oracle=ceiling[i][0].pick))
    by_target = {
        str(t): {k: summarize(v[i :: len(policy.TARGETS)], 4) for k, v in paths.items()}
        for i, t in enumerate(policy.TARGETS)
    }
    return dict(
        houses=len(rows),
        jobs=len(jobs),
        timing=timing,
        methods=results,
        ceiling=limits,
        pairs=pairs,
        by_target=by_target,
        reasons=reasons,
    ), decisions


def test_rows():
    test = policy.load([(461, 36), (481, 36)])
    other = policy.load([(441, 48), (451, 48), (471, 24)])
    if any(network.Split(x["split"]) is not network.Split.TEST for x in test):
        raise ValueError("Unexpected series")
    for getter in (lambda x: x["key"], lambda x: x["base"]["hash"]):
        if len(set(map(getter, test + other))) != len(test + other):
            raise ValueError("Repeated geometry or base")
    return test


def main():
    torch.set_num_threads(1)
    results, decisions = benchmark(test_rows())
    for name, data in (("results", results), ("decisions", decisions)):
        dest = policy.ROOT / (name + ".json")
        if dest.exists():
            old = json.loads(dest.read_text())
            if data is results:
                old.pop("timing")
                data.pop("timing")
            if old != data:
                raise ValueError(f"Replay mismatch: {name}")
        else:
            dest.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False) + "\n")
    for name, stages in results["methods"].items():
        print(name, stages["4"])


if __name__ == "__main__":
    main()

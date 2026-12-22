"""Postmortem policy and its control, with separate validation houses."""

import functools
import json

import torch

from tools.hybrid.gf88 import evaluate, network, policy

GARDEN_ONLY = 5


def alternatives(menu, history):
    last = history[-1][1]
    other = {
        k: x
        for k, x in menu.items()
        if k != GARDEN_ONLY and not any(last[d] and x[d] for d in ("up", "dw", "down"))
    }
    return other or menu


def propose(base, menu, target, history, *, first):
    if not history:
        return first(base, menu, target, history)
    if (
        len(history) == policy.BUDGET - 1
        and GARDEN_ONLY in menu
        and not any(t["ok"] for _, _, t in history)
    ):
        return GARDEN_ONLY
    full = network.state(base, history, target).s >= 100
    if not full and not history[-1][2]["ok"]:
        menu = alternatives(menu, history)
    choose = first if full and len(history) > 1 else policy.geometry
    return choose(base, menu, target, history)


def extra_rows():
    extra = [
        json.loads(path.read_text()) for path in sorted((policy.ROOT / "extra").glob("*.json"))
    ]
    previous = policy.load([(441, 48), (451, 48), (471, 24), (461, 36), (481, 36)])
    expected = {
        f"{series}-h{i:02}"
        for series, start in ((471, 25), (461, 37), (481, 37))
        for i in range(start, 49)
    }
    expected.remove("461-h47")
    if len(extra) != len(expected) or {d["id"] for d in extra} != expected:
        raise ValueError("Incomplete reserve")
    if len({d["key"] for d in previous + extra}) != len(previous + extra):
        raise ValueError("Repeated geometry")
    return extra


def test_run(rows):
    methods = evaluate.policies()
    methods["switch"] = functools.partial(propose, first=methods["neural"])
    methods["control"] = functools.partial(propose, first=policy.geometry)
    jobs = [(d, t) for d in rows for t in policy.TARGETS]
    scores = {}
    paths = {}
    for name in ("previous", "greedy", "geometry", "neural", "control", "switch"):
        runs = [policy.replay(d, t, methods[name]) for d, t in jobs]
        paths[name] = runs
        out = {str(n): evaluate.summarize(runs, n) for n in (1, 2, 4)}
        costs = [
            next((n for n, step in enumerate(path, 1) if step.value.s >= 100), policy.BUDGET + 1)
            for path in runs
        ]
        out["effort"] = sum(costs) / len(costs)
        scores[name] = out
    pairs = {}
    for name in ("neural", "control", "geometry"):
        pairs[name] = {
            str(n): evaluate.paired(
                [
                    a[n - 1].value.s - b[n - 1].value.s
                    for a, b in zip(paths["switch"], paths[name], strict=True)
                ]
            )
            for n in (1, 2, 4)
        }
    decisions = [
        dict(
            house=d["id"],
            target=t,
            runs={
                name: dict(
                    steps=[s.code for s in runs[i]],
                    pick=runs[i][-1].pick,
                    **runs[i][-1].value._asdict(),
                )
                for name, runs in paths.items()
            },
        )
        for i, (d, t) in enumerate(jobs)
    ]
    return dict(houses=len(rows), scores=scores, pairs=pairs, decisions=decisions)


def main():
    torch.set_num_threads(1)
    diagnosis = [r for r in evaluate.test_rows() if r["id"] in {"461-h22", "481-h12"}]
    results = dict(debug=test_run(diagnosis), extra=test_run(extra_rows()))
    for name, run in results["extra"]["scores"].items():
        print(name, run["4"], round(run["effort"], 3))
    (policy.ROOT / "supplement.json").write_text(json.dumps(results, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()

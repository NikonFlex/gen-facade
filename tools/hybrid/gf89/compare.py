"""Paired decisions at a fixed four calls. No future measurements in previews."""

import functools
import json
from collections import Counter

import torch

from tools.hybrid.gf88 import evaluate, network, policy, second
from tools.hybrid.gf89 import learn


def filtered(choose):
    def act(base, menu, target, history):
        if learn.known(history):
            clean = {k: x for k, x in menu.items() if not learn.details(x, history)[1]}
            menu = clean or menu
        return choose(base, menu, target, history)

    return act


def methods():
    neural = network.controller()
    repair = learn.controller(neural, "detail")
    return dict(
        geometry=policy.geometry,
        neural=neural,
        switch=functools.partial(second.propose, first=neural),
        plain=learn.controller(neural, "plain"),
        detail=repair,
        filtered=filtered(neural),
        combined=filtered(repair),
    )


def episode(row, target, choose):
    steps = policy.replay(row, target, choose)
    results = {a["code"]: a["result"] for a in row["actions"]}
    seen = set()
    repeats = 0
    trace = []
    for step in steps:
        result = results[step.code]
        notes = result.get("notes", [])
        keys = {n["key"] for n in notes}
        repeats += bool(seen & keys)
        seen.update(keys)
        trace.append(dict(code=step.code, reason=step.reason, notes=notes, pick=step.pick))
    final = steps[-1]
    return dict(
        **final.value._asdict(),
        pick=final.pick,
        trace=trace,
        repeats=repeats,
        refused=sum(bool(s.reason) for s in steps),
        detailed=sum(bool(s["notes"]) for s in trace),
    )


def summary(episodes):
    def total(k):
        return sum(d[k] for d in episodes)

    n = len(episodes)
    return dict(
        count=n,
        s=total("s") / n,
        a=total("a") / n,
        full=sum(e["s"] >= 100 for e in episodes),
        refused=total("refused"),
        repeats=total("repeats"),
        detailed=total("detailed"),
        with_new=sum(e["new"] > 0 for e in episodes),
    )


def main():
    torch.set_num_threads(1)
    controllers = methods()
    extra = (
        learn.load(471, 25, 48)
        + learn.load(461, 37, 46)
        + learn.load(461, 48, 48)
        + learn.load(481, 37, 48)
    )
    groups = dict(
        original=learn.load(461, 1, 36) + learn.load(481, 1, 36),
        extra=extra,
        reserve=learn.load(491, 1, 30),
    )
    rows = (
        learn.load(441, 1, 48)
        + learn.load(451, 1, 48)
        + learn.load(471, 1, 24)
        + sum(groups.values(), [])
    )
    if len({r["key"] for r in rows}) != 269:
        raise ValueError("Check outline split")
    report = {}
    for group, houses in groups.items():
        decisions = []
        for house in houses:
            for target in policy.TARGETS:
                runs = {k: episode(house, target, choose) for k, choose in controllers.items()}
                first = runs["neural"]["trace"][0]
                if not all(run["trace"][0] == first for k, run in runs.items() if k != "geometry"):
                    raise ValueError("First decision changed")
                decisions.append(dict(house=house["id"], target=target, runs=runs))
        outcomes = {k: [d["runs"][k] for d in decisions] for k in controllers}
        info = {k: summary(v) for k, v in outcomes.items()}
        for name, stats in info.items():
            print(
                group,
                name,
                round(stats["s"], 3),
                round(stats["a"], 3),
                stats["full"],
                stats["refused"],
                stats["repeats"],
                stats["with_new"],
                flush=True,
            )
        pair = {
            k: evaluate.paired([d["runs"]["detail"]["s"] - d["runs"][k]["s"] for d in decisions])
            for k in controllers
        }
        counts = Counter(
            step["reason"]
            for ep in outcomes["detail"]
            for step in ep["trace"]
            if step["reason"] and not step["notes"]
        )
        report[group] = dict(scores=info, detail_minus=pair, other_reasons=counts)
        (learn.ROOT / (group + ".json")).write_text(
            json.dumps(decisions, ensure_ascii=False) + "\n"
        )
    (learn.ROOT / "results.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    main()

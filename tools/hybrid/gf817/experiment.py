"""Paired replay of the fixed GF8.16 networks with and without row layout search."""

import json
from pathlib import Path

import torch

from tools.hybrid.gf88 import policy
from tools.hybrid.gf815 import play, train
from tools.hybrid.gf816 import experiment as previous
from tools.hybrid.gf816 import feedback

ROOT = Path("outputs/gf817")
FIRST = 2000


def control(doc):
    n = doc["priorCount"]
    codes = [a["code"] for a in doc["actions"]]
    if (
        not 0 < n <= len(codes) <= n + 12
        or len(set(codes)) != len(codes)
        or any(k >= FIRST for k in codes[:n])
        or codes[n:] != list(range(FIRST, FIRST + len(codes) - n))
    ):
        raise ValueError("Invalid menu prefix")
    return dict(doc, actions=doc["actions"][:n])


def switch(menu, history):
    if len(history) < 2 or any(t["ok"] for _, _, t in history):
        return menu
    recent = {k >= FIRST for k, _, _ in history[-2:]}
    return {k: v for k, v in menu.items() if (k >= FIRST) not in recent} or menu


def simulate(models, doc):
    structure = {k: doc[k] for k in ("nodes", "edges")}
    old = control(doc)
    prior, known = play.separate(old)
    scene, answers = play.separate(doc)
    graph = previous.controller(models, train.EDGES, structure, scene[1])
    plain = previous.controller(models, train.NONE, structure, scene[1])

    def alternative(base, menu, target, history):
        return graph(base, switch(menu, history), target, history)

    for ref, new in zip(
        feedback.simulate(models, old), feedback.simulate(models, doc), strict=True
    ):
        target = new["target"]
        methods = new["methods"]
        methods.update(
            old=ref["methods"][train.EDGES],
            old_retry=ref["methods"][feedback.RETRY],
            geometry=play.run(scene, target, policy.geometry, answers),
            no_edges=play.run(scene, target, plain, answers),
            switch=play.run(scene, target, alternative, answers),
            exhaustive=play.ceiling(prior, target, known),
            ceiling=play.ceiling(scene, target, answers),
        )
        yield new


def compare(jobs, a, b):
    pairs = [(job["methods"][a], job["methods"][b]) for job in jobs]
    delta = [x["s"] - y["s"] for x, y in pairs]
    return dict(
        s=play.paired(delta),
        full=play.paired([int(x["s"] == 100) - int(y["s"] == 100) for x, y in pairs]),
        wins=sum(d > 0 for d in delta),
        losses=sum(d < 0 for d in delta),
        solved=sum(x["s"] == 100 > y["s"] for x, y in pairs),
        lost=sum(y["s"] == 100 > x["s"] for x, y in pairs),
    )


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    models = previous.load()
    docs = []
    for i in range(1, 49):
        name = f"551-h{i:02}"
        doc = json.loads((ROOT / "test" / f"{name}.json").read_text())
        ref = json.loads((ROOT / "prior" / f"{name}.json").read_text())
        if doc["id"] != name or any(control(doc)[k] != v for k, v in ref.items()):
            raise ValueError(name)
        docs.append(doc)
    train.unique(docs)
    jobs = [j for doc in docs for j in simulate(models, doc)]
    stats = previous.summarize(jobs)
    for name, row in stats["stats"].items():
        row["row_picks"] = sum(j["methods"][name]["pick"] >= FIRST for j in jobs)
        del row["extra"]
    stats["effects"] = {
        f"{a}-{b}": compare(jobs, a, b)
        for a, b in (
            ("graph", "old"),
            ("retry", "old_retry"),
            ("old_retry", "old"),
            ("retry", "graph"),
            ("switch", "graph"),
            ("ceiling", "exhaustive"),
        )
    }
    previous.write(ROOT / "jobs.json", jobs)
    previous.write(ROOT / "results.json", stats)
    for name, row in stats["stats"].items():
        print(name, row["full"], round(row["s"], 3), round(row["a"], 3), row["row_picks"])


if __name__ == "__main__":
    main()

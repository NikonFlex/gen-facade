"""Registered replication on the 24 selected synthetic homes of series 561."""

import json

import torch

from tools.hybrid.gf88 import policy
from tools.hybrid.gf815 import play, train
from tools.hybrid.gf816 import experiment
from tools.hybrid.gf817 import trim
from tools.hybrid.gf817.experiment import ROOT, compare, control

DIR = ROOT / "confirm"


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    models = experiment.load()
    jobs = []
    docs = [json.loads(p.read_text()) for p in sorted((DIR / "rows").glob("*.json"))]
    expected = [f"561-h{i:02}" for i in range(1, 49) if i == 43 or (i != 41 and i % 4 in (0, 1))]
    if [d["id"] for d in docs] != expected:
        raise ValueError("Wrong validation sample")
    train.unique(docs)
    counts = dict(prior=0, extended=0, prior_kept=0, extended_kept=0)
    for d in docs:
        reasons = d["reasons"]
        batch = [dict(id=d["id"], target=t, methods={}) for t in policy.TARGETS]
        trim.simulate(models, batch, d, reasons)
        for label, src in (("prior", control(d)), ("extended", d)):
            kept = [a for a in src["actions"] if str(a["code"]) not in reasons]
            counts[label] += len(src["actions"])
            counts[label + "_kept"] += len(kept)
            scene, answers = play.separate(dict(d, actions=kept))
            for job in batch:
                key = label + "_ceiling"
                job["methods"][key] = play.ceiling(scene, job["target"], answers)
        jobs.extend(batch)
    names = jobs[0]["methods"]
    stats = {k: play.summarize([j["methods"][k] for j in jobs]) for k in names}
    effects = {k: compare(jobs, "extended_graph", k) for k in names}
    experiment.write(
        DIR / "report.json", dict(counts=counts, stats=stats, effects=effects, jobs=jobs)
    )
    for k, row in stats.items():
        print(k, row["full"], round(row["s"], 3), round(row["a"], 3), row["calls"])


if __name__ == "__main__":
    main()

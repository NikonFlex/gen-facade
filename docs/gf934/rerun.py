"""Полный факторный опыт на одинаковых планах, с учётом всех отказов."""

import csv
import json
import sys

import torch
from adaptive import graph, policies, sizes
from archive import OUT, read
from compare import generate, hits, valid
from dev import load, rows
from train import cases

from lume import data, model
from lume.data.study import calibrate


def methods(kind, net):
    yield "prior", None, True
    yield "mask", net, True
    if kind == "mlp":
        yield "reject", net, False


def evaluate(directory, item, plans, net, options, seed, adjust=None):
    for kind, policy in plans.items():
        cause = ""
        try:
            c, condition = graph(item, policy, options, adjust)
        except ValueError as exc:
            cause = str(exc)
        for arm, provider, guided in methods(kind, net):
            plan, m = None, None
            if not cause:
                plan, m, _ = generate(item, c, condition, provider, seed + item.seed, 8, guided)
            pred = [o for o in plan.openings if not o.is_main_entrance] if plan else []
            if plan:
                messages = m.geometry.rule_messages
                if messages:
                    info = dict(seed=seed, house=item.plan.plan_id, axes=kind, method=arm)
                    print(json.dumps(dict(**info, messages=messages), ensure_ascii=False))
                (directory / f"{item.plan.plan_id}-{kind}-{arm}.json").write_text(
                    plan.model_dump_json()
                )
            yield dict(
                seed=seed,
                id=item.plan.plan_id,
                axes=kind,
                method=arm,
                error=cause,
                sheet=int(bool(plan)),
                geometry=int(bool(plan and valid(plan))),
                phases=int(m.consistency.corner_phase_coherent) if m else "",
                rules=m.geometry.valid_ratio if m else "",
                consistency=m.consistency.consistency_score if m else "",
                predicted=len(pred),
                reference=len(item.windows),
                hits=hits(pred, item.windows),
                blank=sum(
                    not any(o.wall_id == w.wall_id for o in plan.openings) for w in plan.walls
                )
                if plan
                else "",
            )


def main(seed, adjust=None):
    torch.set_num_threads(1)
    directory = OUT / f"v2-{seed}"
    fit = read(directory / "fit.json")
    net = model.load_checkpoint(directory / "real.lume", fit["real"]["sha256"])
    real = cases()
    extra = calibrate(x.record(data.Split.TRAIN) for x in real).balanced(2000)
    states = torch.load(directory / "axes.pt", weights_only=True)
    plans, _ = policies(real + list(extra), seed, states)
    options = sizes(real)
    if list(map(list, options)) != fit["sizes"]:
        raise ValueError("Изменились размеры кандидатов")
    with (directory / "control.csv").open("w") as stream:
        writer = None
        for k, s in rows():
            if s != "val":
                continue
            item = load(k, s)
            for record in evaluate(directory, item, plans, net, options, seed, adjust):
                if writer is None:
                    writer = csv.DictWriter(stream, fieldnames=record, lineterminator="\n")
                    writer.writeheader()
                writer.writerow(record)
                stream.flush()


if __name__ == "__main__":
    main(int(sys.argv[1]))

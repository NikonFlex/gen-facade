"""Проверка точечных контактов с сохранёнными решениями первой серии."""

import csv

import torch
from archive import OUT, write_csv
from dev import load, rows

from lume import contracts, inference, model
from lume.metrics_core.consistency import _segment
from lume.pipeline.rest import _EnsembleProvider
from lume.pipeline.selection import select_portfolio
from lume.pipeline.showcase import _metrics
from lume.pipeline.study import compile_plan


def inspect(item, c, condition, seed, net):
    k = item.plan.plan_id
    key = seed + item.seed
    result = inference.search_trajectories(
        _EnsembleProvider(net, condition),
        contracts.make_rng(key),
        inference.SMCOptions(8, key),
        c.problem,
    )
    sol = select_portfolio(c, result, 1)[0][1]
    if sol.plan.model_dump_json() != (OUT / f"fit-{seed}/{k}-guided.json").read_text():
        raise ValueError(f"Другая раскладка {k}")
    sizes = {w.wall_id: w.width_m for w in sol.sheet.walls_2d}
    touched = [
        z.role.value
        for z in sol.details.finish_zones
        for x in (0, sizes[z.wall_id])
        if any(abs(p.x - x) < 1e-8 for p in z.polygon_m)
        and not _segment(z, x, item.plan.wings[0].eave_height_m)
    ]
    return dict(
        seed=seed,
        id=k,
        excluded_roles=" ".join(sorted(touched)),
        new=int(_metrics(c, sol).consistency.corner_phase_coherent),
    )


def main():
    torch.set_num_threads(1)
    with open("docs/gf934/results/paths.csv") as f:
        previous = {
            (int(r["seed"]), r["id"]): r["phase"] for r in csv.DictReader(f) if r["arm"] == "guided"
        }
    nets = {s: model.load_checkpoint(OUT / f"fit-{s}/mix.lume") for s in range(934, 937)}
    report = []
    for k, s in rows():
        if s != "val":
            continue
        item = load(k, s)
        c = compile_plan(item.plan, item.spec, item.site)
        g = c.context.lattice
        condition = model.build_condition(c.graph, g.lattice, c.domains, g.fixed_openings)
        for seed, net in nets.items():
            report.append(dict(**inspect(item, c, condition, seed, net), old=previous[seed, k]))
    write_csv("corners.csv", report)


if __name__ == "__main__":
    main()

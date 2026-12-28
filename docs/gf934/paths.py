"""Дополнительный счётчик до финальной перевыборки, без изменения случайного потока."""

from dataclasses import replace
from math import isfinite

import torch
from archive import OUT, write_csv
from compare import generate
from dev import load, rows

from lume import model
from lume.pipeline.study import compile_plan


def count(c, condition, item, net, seed, guided):
    counts = []

    def record(step, path):
        value = c.problem.log_potential(step, path)
        if step == 3:
            counts.append(isfinite(value))
        return value

    measured = replace(c, problem=replace(c.problem, log_potential=record))
    plan, metrics, _ = generate(item, measured, condition, net, seed + item.seed, 8, guided)
    arm = "guided" if guided else "reject"
    name = item.plan.plan_id
    target = OUT / f"fit-{seed}/{name}-{arm}.json"
    if bool(plan) != target.exists() or (plan and plan.model_dump_json() != target.read_text()):
        raise ValueError(f"Другая траектория {seed}/{name}/{arm}")
    # При верификации листа возможны повторные обращения к потенциалу.
    if len(counts) < 8:
        raise ValueError("Неполный такт")
    m = metrics.consistency if metrics else None
    return dict(
        seed=seed,
        id=name,
        arm=arm,
        accepted=sum(counts[:8]),
        sheet=int(bool(plan)),
        phase=int(m.corner_phase_coherent) if m else "",
        eave=m.corner_eave_mismatch_m if m else "",
        plinth=m.corner_plinth_mismatch_m if m else "",
        belt=m.corner_belt_mismatch_m if m else "",
    )


def main():
    torch.set_num_threads(1)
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
            for guided in (False, True):
                report.append(count(c, condition, item, net, seed, guided))
    write_csv("paths.csv", report)


if __name__ == "__main__":
    main()

"""Один и тот же контрольный план и бюджет на каждый метод."""

import csv
import sys
import time
from dataclasses import replace
from itertools import combinations
from math import hypot, isfinite
from pathlib import Path

import torch
from dev import load, rows

from lume import contracts, inference, model
from lume.pipeline.baselines import run_rule_based_baseline
from lume.pipeline.rest import _EnsembleProvider
from lume.pipeline.selection import select_portfolio
from lume.pipeline.showcase import _metrics
from lume.pipeline.study import compile_plan


def area(a, b):
    if a.wall_id != b.wall_id:
        return 0
    ax, bx = a.offset_m, b.offset_m
    ay, by = a.sill_m, b.sill_m
    return max(0, min(ax + a.width_m, bx + b.width_m) - max(ax, bx)) * max(
        0, min(ay + a.height_m, by + b.height_m) - max(ay, by)
    )


def hits(pred, refs):
    owners = {}

    def augment(i, seen):
        a = pred[i]
        for j, b in enumerate(refs):
            if j in seen or 3 * area(a, b) < a.width_m * a.height_m + b.width_m * b.height_m:
                continue
            seen.add(j)
            if j not in owners or augment(owners[j], seen):
                owners[j] = i
                return True
        return False

    return sum(augment(i, set()) for i in range(len(pred)))


def valid(plan):
    lengths = {w.wall_id: hypot(w.end.x - w.start.x, w.end.y - w.start.y) for w in plan.walls}
    height = plan.wings[0].eave_height_m
    return all(
        o.offset_m >= -1e-7
        and o.offset_m + o.width_m <= lengths[o.wall_id] + 1e-7
        and o.sill_m >= 0
        and o.sill_m + o.height_m <= height + 1e-7
        for o in plan.openings
    ) and all(area(a, b) < 1e-7 for a, b in combinations(plan.openings, 2))


def generate(item, compiled, condition, net, seed, n, guided):
    if n == 0:
        rule = run_rule_based_baseline(item.plan, item.site, item.spec, seed)
        return rule.plan_with_openings, rule.metrics, 1
    provider = model.AnalyticPrior(condition) if net is None else _EnsembleProvider(net, condition)
    problem = compiled.problem
    if not guided:
        problem = replace(problem, proposal=lambda _k, _p, scores: scores)
    outcome = inference.search_trajectories(
        provider, contracts.make_rng(seed), inference.SMCOptions(n, seed), problem
    )
    pool = select_portfolio(compiled, outcome, 1)
    count = sum(map(isfinite, outcome.batch.log_weights)) if outcome.batch else 0
    if not pool:
        return None, None, count
    solution = pool[0][1]
    return solution.plan, _metrics(compiled, solution), count


def compare(out, seed, nets):
    for k, s in rows():
        if s != "val":
            continue
        item = load(k, s)
        c = compile_plan(item.plan, item.spec, item.site)
        g = c.context.lattice
        condition = model.build_condition(c.graph, g.lattice, c.domains, g.fixed_openings)
        for arm, source, n, guided in [
            ("rule", None, 0, False),
            ("prior", None, 8, True),
            ("ar", "ar", 8, True),
            ("one", "mix", 1, False),
            ("reject", "mix", 8, False),
            ("guided", "mix", 8, True),
            ("synthetic", "synthetic", 8, True),
            ("real", "real", 8, True),
            ("rest", "rest", 8, True),
        ]:
            start = time.monotonic()
            error = ""
            try:
                plan, m, count = generate(
                    item, c, condition, nets.get(source), seed + item.seed, n, guided
                )
            except ValueError as exc:
                if n:
                    raise
                plan, m, count = None, None, 0
                error = str(exc)
            duration = time.monotonic() - start
            pred = [o for o in plan.openings if not o.is_main_entrance] if plan else []
            if plan:
                (out / f"{k}-{arm}.json").write_text(plan.model_dump_json())
            yield dict(
                seed=seed,
                id=k,
                arm=arm,
                particles=n,
                finite=count,
                error=error,
                sheet=int(bool(plan)),
                bounds=int(bool(plan and valid(plan))),
                predicted=len(pred),
                reference=len(item.windows),
                hits=hits(pred, item.windows),
                geometry=m.geometry.valid_ratio if m else "",
                consistency=m.consistency.consistency_score if m else "",
                brief=m.alignment.alignment_score if m else "",
                symmetry=m.harmony.mirror_symmetry_score if m else "",
                flux=m.novelty.total_flux_ulx if m else "",
                seconds=round(duration, 5),
            )


def main(seed):
    torch.set_num_threads(1)
    out = Path(f"outputs/gf934/fit-{seed}")
    nets = {
        arm: model.load_checkpoint(out / (arm + ".lume"))
        for arm in ("mix", "real", "synthetic", "ar")
    }
    nets["rest"] = model.load_checkpoint(out / "rest/wall.lume")
    with (out / "compare.csv").open("w") as stream:
        writer = None
        for row in compare(out, seed, nets):
            if writer is None:
                writer = csv.DictWriter(stream, fieldnames=row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            stream.flush()


if __name__ == "__main__":
    main(int(sys.argv[1]))

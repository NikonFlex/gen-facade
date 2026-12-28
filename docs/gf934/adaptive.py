"""Два варианта предложения рядов с одними признаками и общей проверкой геометрии."""

from math import dist
from statistics import median

import torch
from axes import fit, regressor, walls

from lume import model
from lume.pipeline.corpus import House
from lume.pipeline.study import compile_plan, project


def library(items):
    samples = []
    for item in items:
        for key, level, length, pitch, f in walls(item.plan):
            centers = sorted(
                (o.offset_m + o.width_m / 2) / length
                for o in item.windows
                if o.wall_id == key and int(o.sill_m / pitch) == level
            )
            samples.append((f, centers))
    return samples


def neighbors(bank, f):
    closest = sorted(bank, key=lambda t: dist(f, t[0]))
    count = int(median(len(row) for _, row in closest[:9]))
    same = [r for _, r in closest if len(r) == count][:9]
    return [median(r[j] for r in same) for j in range(count)]


@torch.no_grad()
def neural(nets, f, length):
    count, size = nets
    n = round(count(torch.tensor(f)).item())
    centers = []
    for j in range(n):
        grid = (j + 0.5) / n
        shift = size(torch.tensor([*f, n / 4, grid]))[0].item()
        centers.append(grid + shift / length)
    return centers


def position(plan, policy):
    result = {}
    for key, level, length, _, f in walls(plan):
        positions = []
        for fraction in sorted(policy(f, length)):
            x = round(fraction * length * 20) / 20
            if min(x, length - x) < 0.35 or any(abs(x - v) < 2.05 for v in positions):
                continue
            if level == 0 and any(
                o.wall_id == key and abs(x - o.offset_m - o.width_m / 2) < o.width_m / 2 + 1.05
                for o in plan.openings
            ):
                continue
            positions.append(x)
        result[key, level + 1] = tuple(positions)
    return result


def policies(items, seed, states=None):
    if states is None:
        torch.manual_seed(seed)
        nets = fit(items)
    else:
        nets = (regressor(8, 1), regressor(10, 4))
        for net, state in zip(nets, states, strict=True):
            net.load_state_dict(state)
            net.eval()
    bank = library(items)
    return {
        "mlp": lambda f, length: neural(nets, f, length),
        "knn": lambda f, _length: neighbors(bank, f),
    }, nets


def sizes(items):
    # Парные медианы по квартилям ширины, узкий резерв на коротких стенах.
    all_windows = sorted((w.width_m, w.height_m) for item in items for w in item.windows)
    choices = [(0.6, 0.9)]
    for i in range(4):
        rows = all_windows[len(all_windows) * i // 4 : len(all_windows) * (i + 1) // 4]
        w, h = (round(median(v), 2) for v in zip(*rows, strict=True))
        choices.append((min(w, 2.0), h))
    return tuple(dict.fromkeys(choices))


def graph(item, policy, options, adjust=None):
    rows = position(item.plan, policy)
    if adjust is not None:
        rows, options = adjust(item.plan, rows, options)
    c = compile_plan(item.plan, item.spec, item.site, axes=rows, sizes_m=options)
    grid = c.context.lattice
    condition = model.build_condition(c.graph, grid.lattice, c.domains, grid.fixed_openings)
    return c, condition


def train_house(item, policy, options):
    c, condition = graph(item, policy, options)
    return House(c, condition, project(c, item.windows, fit_height=True))

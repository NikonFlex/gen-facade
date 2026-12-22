"""Fixed-budget decision rules. Only revealed trials may change the incumbent."""

import json
import math
from collections import defaultdict
from itertools import pairwise
from pathlib import Path

from . import features

OUT = Path("outputs")
ACTIONS = Path(__file__).with_name("actions.json")
EPS = 1e-8
GOALS = tuple(g.value for g in features.GOALS)
FIRST = {
    "light": [(x, 0, 0) for x in (30, 20, 10)],
    "privacy": [(0, -20, 0), (0, -10, 0), (0, 0, 20), (0, 0, -20)],
    "balance": [(20, -10, 0), (30, 0, 0), (0, -20, 0), (10, 0, 0), (0, -10, 0)],
}


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False) + "\n")


def components(base, result):
    if not base["living"] > 0 or not result["living"] > 0:
        raise ValueError("Нет света в гостиной")
    light = min(1.0, result["living"] / base["living"] - 1.0)
    rays = base["privateRays"]
    privacy = 1.0 - result["privateRays"] / rays if rays else 0.0
    return dict(light=light, privacy=privacy, balance=(light + privacy) / 2)


def choose(gains, order, k):
    if len(gains) != len(order) or set(gains) != set(order) or not 1 <= k <= len(order):
        raise ValueError("Неполный порядок действий или неверный бюджет")
    best, value = 0, 0
    for action in order[:k]:
        if gains[action] > value + EPS:
            best, value = action, gains[action]
    return best


def uniform(gains, k):
    """Probability that rank i is the highest in a uniformly drawn subset."""
    return sum(
        max(0, gain) * math.comb(i, k - 1) for i, gain in enumerate(sorted(gains))
    ) / math.comb(len(gains), k)


def learn_order(examples, greedy):
    left, result = sorted(examples[0]), []
    best = [0.0] * len(examples)
    while left:

        def marginal(action, incumbent=best):
            return sum(max(0, row[action] - x) for row, x in zip(examples, incumbent, strict=True))

        pick = max(left, key=marginal)
        result.append(pick)
        left.remove(pick)
        if greedy:
            best = [max(v, r[pick]) for v, r in zip(best, examples, strict=True)]
    return result


def heuristic(actions, goal):
    lookup = {(a["living"], a["standard"], a["shift"]): a["id"] for a in actions}
    start = [lookup[k] for k in FIRST[goal]]
    return start + sorted(set(lookup.values()) - set(start))


def conflicts(ctx, action, cfg):
    """Cheap analytic estimate, deliberately independent of the scene generator."""
    rows = defaultdict(list)
    corners, piers, room = 0, 0, 0
    params = features._action_deltas(action, cfg)
    for op, u, width in features._transformed_openings(ctx.openings, params):
        low, high = u - width / 2, u + width / 2
        rows[op.wall, op.floor].append((low, high))
        if op.kind == features.WINDOW_KIND:
            edge = min(low, ctx.wall_lengths[op.wall] - high)
            corners += edge + EPS < cfg["min_corner_m"]
            room += min(low - op.room_from, op.room_to - high) < -EPS
    for row in rows.values():
        piers += sum(b[0] - a[1] + EPS < cfg["min_pier_m"] for a, b in pairwise(sorted(row)))
    return corners, piers, room


def suspect(home, actions):
    cfg = features.load_config()
    ctx = features.load_house_context(Path(home["dir"]), cfg)
    control = conflicts(ctx, dict(living=0, standard=0, shift=0), cfg)
    return {
        a["id"]: any(x > y for x, y in zip(conflicts(ctx, a, cfg), control, strict=True))
        for a in actions
    }


def measured(key, actions):
    data = read(OUT / "rows" / f"{key}.json")
    if data["id"] != key or [r["action"] for r in data["trials"]] != [a["id"] for a in actions]:
        raise ValueError(f"{key} — неполная серия")
    gains = {goal: {} for goal in GOALS}
    for trial in data["trials"]:
        if not isinstance(trial["ok"], bool) or not math.isfinite(trial["ms"]):
            raise ValueError(f"{key} — ошибка записи")
        result = trial["result"] if trial["ok"] else data["base"]
        for goal, value in components(data["base"], result).items():
            gains[goal][trial["action"]] = value if value > EPS else 0
    return gains


def controls(index, actions):
    train = [measured(h["id"], actions) for h in index if h["split"] == "train"]
    result = {}
    for goal in GOALS:
        data = [g[goal] for g in train]
        result[goal] = dict(
            heuristic=heuristic(actions, goal),
            prior=learn_order(data, False),
            greedy=learn_order(data, True),
        )
    return result


def plans(index, actions):
    methods = controls(index, actions)
    for home in index:
        if home["split"] == "train":
            continue
        risk = suspect(home, actions)
        for goal, orders in methods.items():
            analytic = sorted(orders["greedy"], key=risk.__getitem__)
            for name, order in dict(**orders, analytic=analytic).items():
                yield dict(id=home["id"], goal=goal, method=name, order=order)


if __name__ == "__main__":
    save(OUT / "programs.json", list(plans(read(OUT / "index.json"), read(ACTIONS))))

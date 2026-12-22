"""Blind replay of frozen orders on complete action grids, gf#782."""

import sys
from itertools import product

import numpy

from . import budget
from .budget import EPS, GOALS, OUT, read, save

LIMITS = (1, 3, 5)
MAIN = 3
PROGRAMS = ("heuristic", "prior", "greedy", "analytic")
NETS = ("mlp1", "mlp2")
LABELS = {
    "base": "Исходный дом",
    "heuristic": "Правила по цели",
    "prior": "Средний выигрыш",
    "greedy": "Жадный поиск",
    "analytic": "Поиск с проверкой зазоров",
    "mlp1": "Сеть 1 · базовая",
    "mlp2": "Сеть 2 · геометрия",
    "oracle": "Перебор 19 правок",
}


def organize(keys, records):
    result = {}
    for r in records:
        idx = r["id"], r["goal"], r["method"]
        if idx in result:
            raise ValueError(f"Повтор {idx}")
        result[idx] = r["order"]
    if set(product(keys, GOALS, PROGRAMS + NETS)) != result.keys():
        raise ValueError("Неполная матрица")
    return result


def compare(left, right):
    delta = (numpy.asarray(left) - numpy.asarray(right)).mean(axis=1)
    rng = numpy.random.default_rng(782)
    samples = rng.choice(delta, (10_000, len(delta))).mean(axis=1)
    return dict(
        diff=float(delta.mean() * 100),
        interval=(numpy.quantile(samples, [0.025, 0.975]) * 100).tolist(),
        wins=int(sum(delta > EPS)),
        ties=int(sum(abs(delta) <= EPS)),
        losses=int(sum(delta < -EPS)),
    )


def evaluate(keys, orders, gains, k, methods=LABELS):
    scores = {name: [] for name in [*methods, "random"]}
    cases = []
    for key, goal in product(keys, GOALS):
        target = gains[key][goal]
        scores["random"].append(budget.uniform(target.values(), k))
        for name in methods:
            if name == "base":
                order, action = [], 0
            elif name == "oracle":
                order = list(target)
                action = budget.choose(target, order, len(order))
            else:
                plan = orders[key, goal, name]
                order = plan[:k]
                action = budget.choose(target, plan, k)
            value = target[action] if action else 0.0
            scores[name].append(value)
            cases.append(
                dict(
                    id=key, goal=goal, method=name, action=action, score=value * 100, attempts=order
                )
            )
    arrays = {n: numpy.asarray(v).reshape(len(keys), len(GOALS)) for n, v in scores.items()}
    return arrays, cases


def stats(matrix):
    means = matrix.mean(axis=0) * 100
    return dict(
        score=float(means.mean()),
        improved=int((matrix > EPS).sum()),
        goals=dict(zip(GOALS, means.tolist(), strict=True)),
        counts=dict(zip(GOALS, (matrix > EPS).sum(axis=0).tolist(), strict=True)),
    )


def summarize(scores):
    by_method = {name: stats(m) for name, m in scores.items()}
    # A fractional expected gain is not a single random run's number of wins.
    by_method["random"].pop("improved")
    by_method["random"].pop("counts")
    comparisons = {
        n: {p: compare(scores[n], scores[p]) for p in PROGRAMS + ("random",)} for n in NETS
    }
    return dict(methods=by_method, comparisons=comparisons)


def inspect_choice(row, case):
    base = row["base"]
    trials = {r["action"]: r for r in row["trials"]}
    selected = trials[case["action"]]["result"] if case["action"] else base
    attempts = [trials[i] for i in case["attempts"]]
    lux = selected["living"] - base["living"]
    rays = base["privateRays"] - selected["privateRays"]
    return dict(
        lux=lux,
        rays=rays,
        both=lux > EPS and rays > 0,
        dimmer=any(selected["lux"][k] < v - EPS for k, v in base["lux"].items()),
        exposed=any(selected["rays"][k] > v for k, v in base["rays"].items()),
        checks=len(attempts),
        rejected=sum(not t["ok"] for t in attempts),
        ms=sum(t["ms"] for t in attempts),
    )


def effects(keys, cases):
    rows = {k: read(OUT / "rows" / f"{k}.json") for k in keys}
    result = {}
    for c in cases:
        fields = result.setdefault(c["method"], {}).setdefault(c["goal"], {})
        for k, v in inspect_choice(rows[c["id"]], c).items():
            fields[k] = fields.get(k, 0) + v
    return result


def study(keys, orders, gains):
    data = {}
    for k in LIMITS:
        scores, cases = evaluate(keys, orders, gains, k)
        data[k] = summarize(scores)
        data[k]["totals"] = effects(keys, cases)
        if k == MAIN:
            data["cases"] = cases
    return data


def pick(group, names):
    methods = group[MAIN]["methods"]
    high = max(methods[n]["score"] for n in names)
    return next(n for n in names if methods[n]["score"] >= high - EPS * 100)


def gallery(full, strict, frozen):
    rows = full[MAIN]["methods"]
    models = [dict(method=m, label=label, **rows[m]) for m, label in LABELS.items()]
    net = frozen["network"]
    control = pick(strict, PROGRAMS)
    table = strict[MAIN]["methods"]
    summary = (
        f"На 24 отложенных домах {LABELS[net].lower()} набрала "
        f"{table[net]['score']:.2f} балла, лучший алгоритм «{LABELS[control]}» "
        f"набрал {table[control]['score']:.2f}. Ниже все 48 домов, включая близкие к обучению."
    )
    return dict(
        title="Свет и приватность",
        summary=summary,
        network=net,
        methods=models,
        cases=full["cases"],
    )


def collect(part):
    keys = [r["id"] for r in read(OUT / "index.json") if r["split"] == part]
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("Пустая выборка или повтор")
    policies = read(OUT / ("dev-policy.json" if part == "dev" else "policy.json"))
    programs = [r for r in read(OUT / "programs.json") if r["id"] in keys]
    orders = organize(keys, programs + policies)
    actions = read(budget.ACTIONS)
    for order in orders.values():
        budget.choose(dict.fromkeys((a["id"] for a in actions), 0), order, MAIN)
    gains = {key: budget.measured(key, actions) for key in keys}
    return keys, orders, gains


def main(part):
    keys, orders, gains = collect(part)
    full = study(keys, orders, gains)
    save(OUT / f"{part}-results.json", full)
    if part == "dev":
        winners = dict(network=pick(full, NETS), program=pick(full, PROGRAMS))
        save(OUT / "selection.json", winners)
        print(winners)
    else:
        audit = read(OUT / "cohort.json")
        strict = study([k for k in keys if audit[k]["strict"]], orders, gains)
        save(OUT / "strict-results.json", strict)
        save(OUT / "gallery.json", gallery(full, strict, read(OUT / "selection.json")))
        print("strict", strict[MAIN])
    print(part, full[MAIN]["methods"])


if __name__ == "__main__":
    main(sys.argv[1])

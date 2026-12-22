"""One fixed first action and two complementary attempts, gf#782."""

import hashlib
import sys
from itertools import combinations, product
from pathlib import Path

import torch

from . import budget, cohort, confirm, features, learn, report
from .budget import GOALS, OUT, read, save
from .pair_model import predict_pair, train_pair

ROOT = OUT / "series451"
LOCK = ROOT / "orders.sha.json"
SEEDS = (7821, 7822, 7823)
NAMES = {
    "base": "Исходный дом",
    "heuristic": "Правила по цели",
    "greedy": "Жадный поиск",
    "analytic": "Жадный с проверкой зазоров",
    "static": "Средний прирост пары",
    "filtered": "Средний прирост пары с проверкой зазоров",
    "hybrid": "Сеть выбирает пару",
    "oracle": "Перебор 19 правок",
}


def pairs(ids, first):
    return list(combinations(sorted(set(ids) - {first}), 2))


def labels(gains, first, options):
    return [max(0.0, max(gains[a], gains[b]) - gains[first]) for a, b in options]


def risk(pair, flags):
    return sum(int(flags.get(a, False)) for a in pair)


def select(options, scores, flags):
    return min(
        (risk(pair, flags), -score, pair) for pair, score in zip(options, scores, strict=True)
    )[2]


def tensor(homes, actions):
    x = learn._build_feature_matrix(
        homes, actions, features.FeatureSet.MARGINS, features.load_config()
    )
    return x.reshape(len(homes), len(actions), -1)


def fit_goal(goal, x, y, test):
    predictions = []
    for seed in SEEDS:
        state = train_pair(x, y, seed)
        torch.save(state, ROOT / f"{goal}-{seed}.pt")
        predictions.append(predict_pair(state, test))
    return torch.stack(predictions).mean(dim=0).tolist()


def fit(refs, new, flags, actions):
    measured = [budget.measured(h["id"], actions) for h in refs]
    x, test = tensor(refs, actions), tensor(new, actions)
    orders, stats = {}, {}
    for goal in GOALS:
        data = [d[goal] for d in measured]
        greedy = budget.learn_order(data, True)
        first = greedy[0]
        options = pairs(greedy, first)
        y = torch.tensor([labels(g, first, options) for g in data], dtype=torch.float32)
        mean = y.mean(dim=0).tolist()
        pred = fit_goal(goal, x, y, test)
        stats[goal] = dict(first=first, positive=int((y > 0).sum()), total=y.numel())
        for home, scores in zip(new, pred, strict=True):
            key = home["id"]
            mask = flags[key]
            plans = {
                "heuristic": budget.heuristic(actions, goal),
                "greedy": greedy,
                "analytic": sorted(greedy, key=mask.__getitem__),
                "static": [first, *select(options, mean, {})],
                "filtered": [first, *select(options, mean, mask)],
                "hybrid": [first, *select(options, scores, mask)],
            }
            orders.setdefault(key, {})[goal] = {
                name: seq + sorted(set(greedy) - set(seq)) for name, seq in plans.items()
            }
    save(ROOT / "training.json", stats)
    return orders


def plan():
    if LOCK.exists():
        raise FileExistsError(LOCK)
    new = [cohort.house(ROOT.resolve(), "test", i)[0] for i in range(1, 49)]
    refs = read(OUT / "index.json") + read(confirm.FRESH / "index.json")
    if len({r["id"] for r in refs + new}) != 193:
        raise ValueError("Incomplete or overlapping series")
    confirm.blind(OUT, [h["id"] for h in new])
    actions = read(budget.ACTIONS)
    flags = {h["id"]: budget.suspect(h, actions) for h in new}
    save(ROOT / "index.json", new)
    save(ROOT / "distance.json", {h["id"]: confirm.distance(h, refs) for h in new})
    save(ROOT / "flags.json", flags)
    orders = fit(refs, new, flags, actions)
    save(ROOT / "plans.json", orders)
    files = [
        *ROOT.glob("*.json"),
        *ROOT.glob("*.pt"),
        budget.ACTIONS,
        Path(__file__),
        Path(__file__).with_name("pair_model.py"),
        Path("docs/hybrid/gf5/pair.md"),
    ]
    save(LOCK, {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in files})


def ceiling(keys, orders, gains):
    flags = read(ROOT / "flags.json")
    matrix = []
    for key in keys:
        mask = {int(i): v for i, v in flags[key].items()}
        row = []
        for goal in GOALS:
            d = gains[key][goal]
            first = orders[key, goal, "hybrid"][0]
            options = pairs(d, first)
            pair = select(options, labels(d, first, options), mask)
            row.append(max(d[first], *(d[i] for i in pair)))
        matrix.append(row)
    return report.stats(torch.tensor(matrix, dtype=torch.float64).numpy())


def study(keys, plans, gains):
    orders = {
        (key, goal, name): order
        for key, goal in product(keys, GOALS)
        for name, order in plans[key][goal].items()
    }
    scores, cases = report.evaluate(keys, orders, gains, 3, NAMES)
    result = dict(
        methods={n: report.stats(m) for n, m in scores.items()},
        comparisons={
            n: report.compare(scores["hybrid"], s) for n, s in scores.items() if n != "hybrid"
        },
        ceiling=ceiling(keys, orders, gains),
        totals=report.effects(keys, cases),
    )
    for name in ("improved", "counts"):
        result["methods"]["random"].pop(name)
    return {"3": result, "cases": cases}


def score():
    confirm.verify(Path(), read(LOCK))
    distances = read(ROOT / "distance.json")
    plans = read(ROOT / "plans.json")
    actions = read(budget.ACTIONS)
    gains = {key: budget.measured(key, actions) for key in plans}
    far = [k for k in plans if distances[k] > cohort.split._NEAR + 1e-12]
    for group, keys in [("all", list(plans)), ("far", far)]:
        print(group, len(keys))
        if keys:
            save(ROOT / f"{group}-results.json", study(keys, plans, gains))


if __name__ == "__main__":
    {"plan": plan, "score": score}[sys.argv[1]]()

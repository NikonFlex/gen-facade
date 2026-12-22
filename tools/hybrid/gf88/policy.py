"""One proposal at a time. Only play() receives the evaluator."""

import json
from pathlib import Path
from typing import NamedTuple

ROOT = Path("outputs/gf88")
TARGETS = (5, 10, 15)
BUDGET = 4
QUEUE = (8, 1, 7, 5)
EPS = 1e-6
# Analytical screen using 3.7 lib.rules (verified in tests/gf88.test.mjs).
LINTEL, PIER, CORNER = 0.34, 0.38, 0.45


class Value(NamedTuple):
    s: float
    a: float
    new: int


class Step(NamedTuple):
    code: int
    pick: int
    value: Value
    reason: str


def value(base, t, target):
    if not t["ok"]:
        return None
    gain = 100 * (t["lux"] / base["lux"] - 1)
    s = 30 * int(t["garden"]) + 70 * max(0, min(gain / target, 1))
    new = sum(
        old is not False and current is False
        for old, current in zip(base["flags"], t["flags"], strict=True)
    )
    return Value(round(s, 7), t["a"], new)


def play(base, actions, target, choose, engine, budget=BUDGET):
    menu = dict(actions)
    best = value(base, base, target)
    pick = 0
    size = 0
    history = []
    steps = []
    for _ in range(budget):
        code = choose(base, menu, target, history)
        if code not in menu:
            raise ValueError(f"Forbidden or repeated action {code}")
        x = menu.pop(code)
        t = engine(code)
        current = value(base, t, target)
        edit = x["delta"] + x["shift"]
        if current and (current.s, current.a, -edit) > (best.s, best.a, -size):
            pick, best, size = code, current, edit
        history.append((code, x, t))
        steps.append(Step(code, pick, best, t.get("reason", "")))
    return steps


def replay(row, target, choose, budget=BUDGET):
    by_code = {a["code"]: a for a in row["actions"]}
    if len(by_code) != len(row["actions"]):
        raise ValueError("Duplicate action")
    previews = {k: a["x"] for k, a in by_code.items()}
    return play(row["base"], previews, target, choose, lambda k: by_code[k]["result"], budget)


def fixed(orders):
    def choose(base, menu, target, history):
        return next(c for c in orders[str(target)] if c in menu)

    return choose


previous = fixed({str(t): QUEUE for t in TARGETS})


def estimated(x):
    # At equal area, glass above the eye gives a different response from a sill.
    return x["projected"] + (0.5 * x["up"] - 0.8 * x["down"])


def risks(x):
    return [
        not x["grid"],
        x["clear"] < -EPS,
        x["lintel"] < LINTEL - EPS,
        x["gap"] < PIER - EPS,
        x["edge"] < CORNER - EPS,
        x["aspect"] < -EPS,
    ]


def geometry(base, menu, target, history):
    def order(code):
        x = menu[code]
        risk = sum(risks(x))
        predicted = estimated(x)
        if predicted > 0:
            similar = [
                100 * (t["lux"] / base["lux"] - 1) / estimated(y)
                for _, y, t in history
                if t["ok"] and estimated(y) > 0 and (x["up"] > 0) == (y["up"] > 0)
            ]
            if similar:
                predicted *= sum(similar) / len(similar)
        return (
            -risk,
            min(predicted, target),
            -x["glass"],
            -int(x["heads"] > 0.15 + EPS),
            -x["shift"] - x["delta"],
        )

    return max(menu, key=order)


def greedy(train):
    # Greedy maximum coverage on training tasks, including fallback for unavailable actions.
    orders = {}
    for target in TARGETS:
        tables = []
        for row in train:
            tab = {a["code"]: value(row["base"], a["result"], target) for a in row["actions"]}
            tab[0] = value(row["base"], row["base"], target)
            tables.append(tab)
        left = sorted(set().union(*(t.keys() for t in tables)) - {0})
        order = []
        while left:

            def quality(code, order=order, tables=tables):
                candidates = [
                    max((v.s, v.a) for k in [0, *order, code] if (v := tab.get(k)))
                    for tab in tables
                ]
                return (
                    sum(s for s, a in candidates),
                    sum(a for s, a in candidates),
                    sum(tab[code].s for tab in tables if tab.get(code)),
                )

            best = max(left, key=quality)
            order.append(best)
            left.remove(best)
        orders[str(target)] = order
    return orders


def load(series):
    rows = []
    for prefix, n in series:
        for i in range(1, n + 1):
            hid = f"{prefix}-h{i:02}"
            d = json.loads((ROOT / "rows" / (hid + ".json")).read_text())
            if d["id"] != hid or not d["base"]["ok"] or d["base"]["lux"] <= 0:
                raise ValueError(hid)
            rows.append(d)
    return rows

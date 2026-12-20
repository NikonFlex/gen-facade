"""F23. Точная стоимость достижения отметок вложенными правками с ограничениями по скату."""
import math
from typing import NamedTuple

EPS = 1e-6  # мм
SCOPES = ('one', 'row', 'floor', 'house')


class Item(NamedTuple):
    id: str
    level: int
    side: str
    cap: float
    target: tuple | None


class Grid(NamedTuple):
    tol: float
    step: int
    fit: bool = False


class Change(NamedTuple):
    scope: str
    id: str
    pair: tuple


def accepts(item, pair, tol):
    return item.target is not None and all(abs(x-y) <= tol+EPS
                                           for x, y in zip(pair, item.target, strict=True))


def labels(items, grid):
    """Для любого непустого набора достижимых целей достаточно левого нижнего угла."""
    def least(value):
        return max(0, math.ceil((value-grid.tol-EPS)/grid.step)*grid.step)

    lows = {least(i.target[0]) for i in items if i.target}
    tops = {least(i.target[1]) for i in items if i.target}
    return sorted({(x, max(x+300, y)) for x in lows for y in tops})


def prune(curves):
    # Стоимость -> (попадания, последовательность). Без прироста более дорогой путь лишний.
    merged = {}
    for curve in curves:
        for cost, (hits, trail) in curve.items():
            previous = merged.get(cost)
            if previous is None or (-hits, trail) < (-previous[0], previous[1]):
                merged[cost] = hits, trail
    result = {}
    best_hits = -1
    for cost in sorted(merged):
        if merged[cost][0] > best_hits:
            result[cost] = merged[cost]
            best_hits = merged[cost][0]
    return result


def add(a, b):
    return prune({i+j: (x+y, p+q)} for i, (x, p) in a.items() for j, (y, q) in b.items())


def subgroups(items, depth):
    key = [None, 'id', 'side', 'level'][depth]
    keys = sorted({getattr(i, key) for i in items})
    return [[i for i in items if getattr(i, key) == k] for k in keys]


def overwrite(items, depth, inherited, grid):
    ceiling = min(i.cap for i in items)
    curves = []
    for pair, curve in inherited.items():
        if not grid.fit and pair[1] > ceiling+EPS:
            continue
        if pair[1] > 12000 or any(v % grid.step for v in pair):
            continue
        command = Change(SCOPES[depth], items[0].id, pair)
        curves.append({k+1: (h, (command,)+p) for k, (h, p) in curve.items()})
    return prune(curves)


def score(leaf, pair, grid):
    if grid.fit:
        pair = min(pair[0], leaf.cap-300), min(pair[1], leaf.cap)
    return int(accepts(leaf, pair, grid.tol))


def node(items, depth, grid, options):
    pairs, allowed = options
    if depth == 0:
        inherited = {p: {0: (score(items[0], p, grid), ())} for p in pairs}
    else:
        inherited = {p: {0: (0, ())} for p in pairs}
        for group in subgroups(items, depth):
            child = node(group, depth-1, grid, options)
            inherited = {p: add(inherited[p], child[p]) for p in pairs}
    if depth >= allowed:
        return inherited
    replacement = overwrite(items, depth, inherited, grid)
    return {p: prune((c, replacement)) for p, c in inherited.items()}


def solve(items, initial, grid, allowed):
    if not items or not 1 <= allowed <= 4 or len(set(i.id for i in items)) != len(items):
        raise ValueError('Пустой или неоднозначный набор')
    if grid.tol < 0 or grid.step <= 0 or 300 % grid.step:
        raise ValueError('Неверные допуск или шаг')
    ceiling = min(i.cap for i in items)
    limit = 12000 if grid.fit else min(ceiling+EPS, 12000)
    if ceiling < 300 or initial[0] < 0 or not initial[0]+300 <= initial[1] <= limit:
        raise ValueError('Недопустимая исходная версия')
    pairs = labels(items, grid)
    if initial not in pairs:
        pairs.append(initial)
    # Исходная пара разрешена бесплатно по наследованию, в правке нужна кратность сетке.
    return node(items, 3, grid, (pairs, allowed))[initial]


def best(curve, limit):
    return curve[max(k for k in curve if k <= limit)]

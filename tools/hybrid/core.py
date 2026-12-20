"""Геометрия gf#783. На вход алгоритмов подаются только строки плана."""
import tomllib
from pathlib import Path
from statistics import mean
from typing import NamedTuple

from genfacade.metrics.house_plan import maximum_matching
from genfacade.schema import EPS

P = tomllib.loads(Path(__file__).with_name("params.toml").read_text())


class Box(NamedTuple):
    x: float
    y: float
    w: float
    h: float


class Row(NamedTuple):
    side: int
    floor: int
    left: float
    right: float
    base: float
    height: float
    gaps: tuple
    blocked: tuple
    limits: tuple
    zones: tuple = ()


def vertical(row, ratios):
    low, high = ratios
    h0 = (high - low) * row.height
    y0 = row.base + low * row.height
    minimum = P['min_ratio'] * row.height
    heights = [min(h0, max(w, minimum)) for _, w in row.gaps]
    avg = mean(heights) if heights else h0
    out = {'genplan': [Box(x, y0, w, h0) for x, w in row.gaps]}
    for name, pos in [('top', 1), ('center', 0.5), ('bottom', 0)]:
        out[name] = [Box(x, y0 + pos * (h0 - h), w, h)
                     for (x, w), h in zip(row.gaps, heights, strict=True)]
        if name != 'center':
            shift = (0.5 - pos) * (h0 - avg)
            out['mean_' + name] = [b._replace(y=b.y + shift) for b in out[name]]
    out['free'] = [b._replace(y=y0 + P['lift'] * (h0 - b.h)) if b.w < minimum else b
                   for b in out['top']]
    shift = mean(y0 + (h0 - b.h) / 2 - b.y for b in out['free']) if heights else 0
    out['mean_free'] = [b._replace(y=b.y + shift) for b in out['free']]
    hmid = (minimum + h0) / 2
    out['constant'] = [Box(x, y0 + (h0 - hmid) / 2, w, hmid) for x, w in row.gaps]
    if any(tuple((b.x, b.w) for b in boxes) != row.gaps for boxes in out.values()):
        raise ValueError('Нарушена горизонтальная привязка')
    return out


def overlap(a, b):
    dx = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    dy = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    return dx * dy if dx > EPS and dy > EPS else 0.


def iou(a, b):
    area = overlap(a, b)
    return area / (a.w * a.h + b.w * b.h - area)


def count(pred, truth, threshold=P["iou"]):
    edges = [[j for j, b in enumerate(truth) if iou(a, b) >= threshold] for a in pred]
    tp = len(maximum_matching(edges))
    return tp, len(pred) - tp, len(truth) - tp


def error(row, boxes):
    for i, b in enumerate(boxes):
        if b.w <= 0 or b.h <= 0 or b.x < row.left - EPS or b.x + b.w > row.right + EPS:
            return 'width'
        if b.y < row.base - EPS or b.y + b.h > row.base + row.height + EPS:
            return 'height'
        for start, end, cap in row.limits:
            if min(end, b.x + b.w) > max(start, b.x) + EPS and b.y + b.h > cap + EPS:
                return 'run'
        if any(overlap(b, obj) for obj in (*row.blocked, *row.zones)):
            return 'blocked'
        if any(overlap(b, obj) for obj in boxes[:i]):
            return 'collision'
    return None

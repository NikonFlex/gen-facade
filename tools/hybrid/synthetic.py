"""Искусственные ряды комнат. Ни одного файла с образцами домов на входе."""
import json
import tomllib
from pathlib import Path
from random import Random
from statistics import mean

import numpy

from tools.hybrid.core import Box, Row, count, error
from tools.hybrid.e1 import OUT
from tools.hybrid.e2 import NAMES, axes

T = tomllib.loads(Path(__file__).with_name('train.toml').read_text())


def opening(rng, wall, room, door):
    start, size = room
    w = rng.uniform(*T['door_width' if door else 'window_width'])
    h = wall.height if door else rng.uniform(*T['window_height'])
    y = 0 if door else min(wall.height - h, rng.uniform(*T['window_sill']))
    w = min(size - 2 * T['edge'], w)
    delta = min((size - w) / 2 - T['edge'], size * T['jitter'])
    x = start + (size - w) / 2 + rng.uniform(-delta, delta)
    return Box(x, y, w, h)


def cases(rng, n, shift):
    span = T['shift_span' if shift else 'train_span']
    for _ in range(n):
        sizes = [rng.uniform(*span) for _ in range(rng.randint(*T['rooms']))]
        level = 1 + int(rng.random() < T['floor_two'])
        wall = Row(0, level, 0, sum(sizes), 0, rng.uniform(*T['floor_height']), (), (), ())
        entry = level == 1 and rng.random() < T['door_chance']
        door = rng.randrange(len(sizes)) if entry else None
        truth = []
        for i, size in enumerate(sizes):
            room = (sum(sizes[:i]), size)
            if i == door:
                wall = wall._replace(blocked=(opening(rng, wall, room, True),))
            elif rng.random() >= T['blank_chance']:
                truth.append(opening(rng, wall, room, False))
        yield wall, truth


def proposals(row, name):
    out = []
    for x in axes(row.right, row.floor, name):
        b = Box(x - 0.6, min(0.9, 0.3 * row.height), 1.2, min(1.4, row.height / 2))
        if min(b.x, row.right - b.x - b.w) < T['edge']:
            continue
        if any(max(o.x - b.x - b.w, b.x - o.x - o.w) < T['clear']
               for o in (*row.blocked, *out)):
            continue
        out.append(b)
    if error(row, out):
        raise ValueError('Недопустимый синтетический вариант')
    return out


def features(row, boxes):
    length = row.right
    centers = sorted(b.x + b.w / 2 for b in boxes)
    doors = [b.x + b.w / 2 for b in row.blocked]
    gaps = [b - a for a, b in zip(centers, centers[1:], strict=False)]
    margins = [min(x, length - x) for x in centers]
    near = [min(abs(x - d) for d in doors) for x in centers] if doors else []
    return [length, row.height, row.floor, len(doors), len(boxes),
            length / max(1, len(boxes) + len(doors)), min(margins, default=0),
            mean(margins or [0]), min(gaps, default=0), max(gaps, default=0),
            abs(mean(centers) - length / 2) if centers else 0,
            min(near, default=0), sum(b.w for b in boxes) / length,
            sum(b.h for b in boxes) / max(1, len(boxes))]


def build(name, seed):
    data = []
    with (OUT / f'{name}.jsonl').open('w') as stream:
        rng = Random(seed)  # noqa: S311 — воспроизводимая симуляция
        for row, truth in cases(rng, T['n_' + name], name == 'shift'):
            stream.write(json.dumps([row, truth]) + '\n')
            variants = [proposals(row, k) for k in NAMES]
            data.append([features(row, v) + [count(v, truth)[0], len(truth)] for v in variants])
    return numpy.array(data, dtype=numpy.float32)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True, parents=True)
    arrays = {k: build(k, T['seed'] + i) for i, k in enumerate(('train', 'val', 'shift'))}
    print({k: a.shape for k, a in arrays.items()})
    numpy.savez_compressed(OUT / 'rooms.npz', **arrays)

"""Независимый генератор контроля E3 с заданной долей остекления."""
import json
import tomllib
from pathlib import Path
from random import Random

from tools.hybrid.core import Box, Row, count, error
from tools.hybrid.e1 import OUT
from tools.hybrid.e2 import NAMES
from tools.hybrid.learn import evaluate
from tools.hybrid.synthetic import T, features, proposals

G = tomllib.loads(Path(__file__).with_suffix('.toml').read_text())


def allocate(row, spans, desired, size):
    width, height, bottom = size
    result = []
    for left, right in spans:
        length = right - left
        capacity = max(0, int((length - 2 * T['edge'] + T['clear']) / (width + T['clear'])))
        n = min(capacity, round(desired * length / row.right))
        if n:
            step = (length - 2 * T['edge'] + T['clear']) / n
            for i in range(n):
                x = left + T['edge'] + (i + 0.5) * step - (width + T['clear']) / 2
                result.append(Box(x, bottom, width, height))
    return result


def glazed(n):
    rng = Random(G['seed'])  # noqa: S311 — воспроизводимая симуляция
    for _ in range(n):
        length, height = rng.uniform(*G['length']), rng.uniform(*T['floor_height'])
        level = 1 + int(rng.random() < T['floor_two'])
        spans, blocked = [(0, length)], ()
        if level == 1 and rng.random() < T['door_chance']:
            w = rng.uniform(*T['door_width'])
            x = rng.uniform(T['edge'], length - w - T['edge'])
            blocked = (Box(x, 0, w, height),)
            spans = [(0, x), (x + w, length)]
        row = Row(0, level, 0, length, 0, height, (), blocked, ())
        w, h = rng.uniform(*T['window_width']), rng.uniform(*T['window_height'])
        bottom = min(height - h, rng.uniform(*T['window_sill']))
        area = rng.uniform(*G['fraction']) * length * height
        truth = allocate(row, spans, area / (w * h), (w, h, bottom))
        if error(row, truth):
            raise ValueError('Пересечение в стресс-тесте')
        yield row, truth


def main():
    import numpy
    import torch

    torch.set_num_threads(1)
    data = []
    with (OUT / 'glazing.jsonl').open('w') as stream:
        for row, truth in glazed(G['rows']):
            stream.write(json.dumps([row, truth]) + '\n')
            pool = [proposals(row, k) for k in NAMES]
            data.append([features(row, v) + [count(v, truth)[0], len(truth)] for v in pool])
    results = evaluate(numpy.asarray(data, dtype=numpy.float32))
    (OUT / 'glazing.json').write_text(json.dumps(results, indent=2))
    print({k: round(v['f1'], 4) for k, v in results.items()})


if __name__ == '__main__':
    main()

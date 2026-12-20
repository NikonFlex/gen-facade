"""F7. Новые форматы и выбор на прежних рядах. Вход не содержит целевых окон."""
import hashlib
import itertools
import json
import tomllib
from collections import Counter
from pathlib import Path

import numpy

from tools.hybrid.fresh.choose import available
from tools.hybrid.fresh.generate import DATA, free, interval, violations
from tools.hybrid.fresh.robust import classes_for

CONFIG = Path(__file__).with_suffix('.toml').read_bytes()
PARAMS = tomllib.loads(CONFIG.decode())
FACTORS = ('', 'X', 'W', 'Z', 'XW', 'XZ', 'WZ', 'XWZ')


def candidates(row, source):
    shifts = [0., *PARAMS['shifts']]
    widths = [None, *PARAMS['widths']]
    fractions = [None, *PARAMS['fractions']]
    for name, proposal in source.items():
        boxes = proposal['boxes']
        for dx, width, z in itertools.product(shifts, widths, fractions):
            if not boxes and (dx or width or z):
                continue
            sizes = dict(width=width) if width else {}
            if z:
                sizes.update(sill=z[0] * row['pitch'], height=(z[1] - z[0]) * row['pitch'])
            offered = [dict(o, offset=o['offset'] + dx, **sizes) for o in boxes]
            factor = ('X' if dx else '') + ('W' if width else '') + ('Z' if z else '')
            yield offered, dict(source=name, factor=factor, dx=dx, width=width, z=z)


def rejected(row, boxes):
    flags = {code for b in boxes for code in violations(row, b)}
    spans = sorted(map(interval, boxes))
    if any(a[1] > b[0] + 1e-8 for a, b in itertools.pairwise(spans)):
        flags.add('overlap')
    return sorted(flags)


def expand(row, source):
    flags, accepted, origins = Counter(), [], []
    attempts = 0
    for boxes, origin in candidates(row, source):
        attempts += 1
        errors = rejected(row, boxes)
        if errors:
            if not origin['factor']:
                raise ValueError('Недопустимый исходный ряд')
            flags.update(errors)
            continue
        accepted.append(boxes)
        origins.append(origin)
    groups = {}
    for i, index in enumerate(classes_for(accepted)):
        if index not in groups:
            groups[index] = dict(id=len(groups), boxes=accepted[index], origins=[])
        groups[index]['origins'].append(origins[i])
    return dict(attempts=attempts, refused=attempts - len(accepted),
                flags=flags, variants=list(groups.values()))


def subset(group, factors):
    return [v for v in group['variants']
            if any(set(g['factor']) <= set(factors) for g in v['origins'])]


def budget(variants, size, seed):
    empty, = [v['id'] for v in variants if not v['boxes']]
    ids = sorted(v['id'] for v in variants if v['boxes'])
    return [empty, *numpy.random.default_rng(seed).choice(ids, size - 1, replace=False).tolist()]


def tied(costs):
    low = min(costs.values())
    return [i for i, cost in costs.items() if cost <= low + 1e-9]


def options(row, group, factors):
    length = available(row)
    variants = subset(group, factors)
    target = .2 * row['pitch'] * length
    areas = {v['id']: sum(b['width'] * b['height'] for b in v['boxes']) for v in variants}
    count = {v['id']: abs(len(v['boxes']) - length / 3) for v in variants}
    glazing = {i: abs(area - target) / 1.8 for i, area in areas.items()}
    return dict(all=list(count), linear=tied(count), glazing=tied(glazing))


def propose(row, source, index):
    if row['windows'] or free(row) != source:
        raise ValueError('Вход или прежний пул изменён')
    result = expand(row, source)
    choices = {k: options(row, result, k) for k in FACTORS}
    size = len(choices['']['all'])
    draws = [budget(result["variants"], size, (PARAMS["first_seed"] + k, index))
             for k in range(PARAMS['repeats'])]
    return dict(result, choices=choices, draws=draws)


def inputs():
    for path in [DATA, DATA.parent / 'lev/cases']:
        yield from sorted(path.iterdir())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(path):
    raw = (path / 'blind.json').read_bytes()
    base = (path / 'blind-pool.json').read_bytes()
    rows, pool = json.loads(raw), json.loads(base)
    result = [propose(row, pool[i], i) for i, row in enumerate(rows)]
    if len(pool) != len(rows):
        raise ValueError('Число рядов изменилось')
    data = dict(config=digest(CONFIG), inputs=digest(raw), base=digest(base), groups=result)
    (path / 'formats.json').write_text(json.dumps(data, allow_nan=False))
    print(path.name, sum(r['attempts'] for r in result), sum(r['refused'] for r in result),
          sum(len(r['variants']) for r in result))


if __name__ == '__main__':
    for directory in inputs():
        run(directory)

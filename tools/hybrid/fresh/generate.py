"""Построение вариантов только по разрешённому входу. Без чтения целей."""
import json
import math
from pathlib import Path

DATA = Path('tmp/hybrid/fresh/cases')
RULES = ('fixed', 'proportional', 'width_center', 'width_head')


def interval(o):
    return o['offset'] - o['width'] / 2, o['offset'] + o['width'] / 2


def clearance(row, o):
    a, b = interval(o)
    length = row['length']
    return row['edge'] + (row['peak'] - row['edge']) * 2 * min(a, length - b) / length


def violations(row, o):
    a, b = interval(o)
    length = row['length']
    errors = []
    if not 0 <= a < b <= length:
        errors.append('wall')
    if o['sill'] < 0 or o['height'] <= 0:
        errors.append('vertical')
    limit = clearance(row, o)
    if o['sill'] + o['height'] > limit + 1e-8:
        errors.append('roof')
    if any(min(b, y) - max(a, x) > 1e-8 for x, y in map(interval, row['doors'])):
        errors.append('door')
    return errors


def vertical(gap, pitch, rule):
    if rule == 'fixed':
        return dict(gap, sill=.9, height=1.2)
    if rule == 'proportional':
        return dict(gap, sill=.30 * pitch, height=.45 * pitch)
    height = min(1.6, max(.6, gap['width']))
    return dict(gap, sill=1.5 - height / 2 if rule == 'width_center' else 2.1 - height,
                height=height)


def given(row):
    result = {}
    for rule in RULES:
        boxes = [vertical(gap, row['pitch'], rule) for gap in row['windows']]
        if any((b['offset'], b['width']) != (a['offset'], a['width'])
               for a, b in zip(row['windows'], boxes, strict=True)):
            raise ValueError('Сдвиг заданного проёма')
        flags = [e for b in boxes for e in violations(row, b)]
        result[rule] = dict(raw=boxes, boxes=[] if flags else boxes, flags=flags)
    return result


def runs(row):
    start = 0.
    for left, right in sorted(map(interval, row['doors'])):
        yield start, left
        start = right
    yield start, row['length']


def layout(sections, step, width):
    for lo, hi in sections:
        count = math.floor((hi - lo) / step + .5)
        if count == 0 or hi - lo < count * width:
            continue
        for i in range(count):
            x = lo + (hi - lo) * (i + .5) / count
            yield dict(offset=x, width=width, sill=.9, height=1.2)


def free(row):
    variants = {'grid': layout([(0, row['length'])], 3., 1.2)}
    for step in (2.4, 3., 3.6, 4.2):
        for width in (1.2, 1.8):
            variants[f'split_{step}_{width}'] = layout(runs(row), step, width)
    variants['empty'] = []
    result = {}
    for name, proposed in variants.items():
        raw = list(proposed)
        boxes = [b for b in raw if not violations(row, b)]
        flags = [e for b in raw for e in violations(row, b)]
        intervals = sorted(map(interval, boxes))
        if any(a[1] > b[0] + 1e-8 for a, b in zip(intervals, intervals[1:], strict=False)):
            raise ValueError('Пересечение окон')
        result[name] = dict(raw=raw, boxes=boxes, flags=flags)
    return result


def main(root=DATA):
    for directory in sorted(root.iterdir()):
        for mode, build in [('given', given), ('blind', free)]:
            rows = json.loads((directory / f'{mode}.json').read_text())
            result = [build(row) for row in rows]
            (directory / f'{mode}-pool.json').write_text(json.dumps(result, allow_nan=False))
            print(directory.name, mode, len(result), 'rows', len(result[0]), 'variants')


if __name__ == '__main__':
    main()

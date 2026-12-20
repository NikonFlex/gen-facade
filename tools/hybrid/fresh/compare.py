"""Данные сравнения на четырёх сторонах. Смотрелка не участвует в выборе."""
import json

from tools.hybrid.fresh.generate import DATA, interval
from tools.hybrid.fresh.measure import frame_target
from tools.hybrid.fresh.volume import VIEW


def polygon(o):
    if 'contour' in o:
        return o['contour']
    a, b = interval(o)
    z, top = o['sill'], o['sill'] + o['height']
    return [[a, z], [b, z], [b, top], [a, top]]


def page(source, mode):
    def load(name):
        return json.loads((source / f'{name}.json').read_text())

    rows = load(mode)
    truth = load('truth')
    pool = load(mode + '-pool')
    scores = load(mode + '-scores')
    for row, variants in zip(rows, pool, strict=True):
        targets = [o for o in truth if o['level'] == row['level'] and o['side'] == row['side']]
        row['truth'] = [polygon(o) for o in targets]
        row['frames'] = [polygon(frame_target(o)) for o in targets if 'frame' in o]
        row['variants'] = [dict(accepted=list(map(polygon, v['boxes'])), raw=len(v['raw']),
                                rejected=[polygon(b) for b in v['raw'] if b not in v['boxes']])
                           for v in variants.values()]
    return dict(rows=rows, scores=scores)


def main():
    report = {path.name: {mode: page(path, mode) for mode in ['given', 'blind']}
              for path in sorted(DATA.iterdir())}
    (VIEW / 'compare.json').write_text(json.dumps(report, allow_nan=False))


if __name__ == '__main__':
    main()

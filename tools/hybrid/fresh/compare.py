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


def selected(pool, path):
    return [list(row.values())[i] for row, i in zip(pool, path, strict=True)]


def append_result(page, name, proposals, truth):
    from tools.hybrid.fresh.measure import score

    rows, stats = page['rows'], page['scores']
    single = [{name: proposal} for proposal in proposals]
    targets = [[o for o in truth if o['level'] == row['level'] and o['side'] == row['side']]
               for row in rows]
    metrics = score(single, targets, 'blind')
    stats['names'].append(name)
    stats['results'][name] = metrics['results'][name]
    if 'visible_frame' in stats:
        frames = [[frame_target(o) for o in group] for group in targets]
        stats['visible_frame'][name] = score(single, frames, 'blind')['results'][name]
    for row, option in zip(rows, proposals, strict=True):
        row['variants'].append(dict(accepted=list(map(polygon, option['boxes'])),
                                    raw=len(option['raw']), rejected=[
                                        polygon(b) for b in option['raw']
                                        if b not in option['boxes']]))


def comparison(path, page):
    def load(name):
        return json.loads((path / f'{name}.json').read_text())

    pool = load('blind-pool')
    truth = load('truth')
    joint = load('corrected')['paths']
    methods = load('choices')['paths']
    for name in ('linear', 'saturated', 'glazing'):
        append_result(page, f'{name}_house', selected(pool, methods[name]['house']), truth)
        for key in ('0.0_0.0', '0.2_0.0', '0.2_0.2'):
            label = f'{name}_{key}'
            append_result(page, label, selected(pool, joint[label]['original']), truth)
    if path.name == 'kit':
        available = load('context')['free']
        for name in ('rooms_0', 'wall_0', 'move_2301_0', 'rooms_1', 'wall_1'):
            boxes = [dict(boxes=b, raw=b, flags=[]) for b in available[name]]
            append_result(page, name, boxes, truth)


def main():
    report = {path.name: {mode: page(path, mode) for mode in ['given', 'blind']}
              for path in sorted(DATA.iterdir())}
    for path in sorted(DATA.iterdir()):
        comparison(path, report[path.name]['blind'])
    (VIEW / 'compare.json').write_text(json.dumps(report, allow_nan=False))


if __name__ == '__main__':
    main()

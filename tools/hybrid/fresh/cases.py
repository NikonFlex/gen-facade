"""Разделение независимых входов и наблюдаемых целей на этапе подготовки F3."""
import json

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.volume import VIEW

DATA = VIEW.parent / 'cases'


def inputs(rows, openings, given):
    result = []
    for row in rows:
        rec = dict(row, doors=[], windows=[])
        for o in openings:
            if (o['side'], o['level']) != (row['side'], row['level']):
                continue
            interval = dict(offset=o['offset'], width=o['width'])
            if o['kind'] == vocab.WINDOW:
                if given:
                    rec['windows'].append(interval)
            else:
                rec['doors'].append(dict(interval, role=o['kind']))
        for key in ['windows', 'doors']:
            rec[key].sort(key=lambda x: x['offset'])
        result.append(rec)
    return result


def outline(house):
    for level in range(2):
        for side in 'SENW':
            gable = side in 'EW'
            step = house['pitch']
            if house['id'] == 'KIT-FZK':
                length = 10. if gable else 12.
                edge = .5 if level else step
                peak = 3.386751 if level and gable else edge
            else:
                roof = house['roof']
                length = roof['depth' if gable else 'width']
                edge = roof['eave'] - step if level else step
                peak = roof['ridge'] - step if level and gable else edge
            yield dict(level=level, side=side, length=length, pitch=step, edge=edge, peak=peak)


def observations(house):
    for box in house['boxes']:
        if 'id' not in box:
            continue
        if 'observation' in box:
            o = box['observation']
            yield dict(id=o['id'], level=o['level'], side=o['wall'], kind=o['kind'],
                       offset=o['offset'], width=o['width'], sill=o['frame'][2], frame=o['frame'],
                       height=o['frame'][3] - o['frame'][2])
        elif box['side']:
            role = 'window' if box['kind'] == vocab.GLASS else 'door'
            if box['id'] == 31079:
                role = 'glazed_door'
            data = {k: box[k] for k in ('id', 'level', 'side', 'offset', 'width', 'sill', 'height')}
            contour = box['profile']['outline']
            x0 = (min(x for x, _ in contour) + max(x for x, _ in contour)) / 2
            sign = -1 if box['side'] in ('W', 'N') else 1
            shape = [(box['offset'] + (x - x0) * sign, z - box['level'] * house['pitch'])
                     for x, z in contour]
            yield dict(**data, kind=role, contour=shape)


def prepare(house, glazed):
    return separate(list(outline(house)), list(observations(house)), glazed)


def separate(rows, openings, glazed):
    if glazed:
        for o in openings:
            if o['kind'] == 'glazed_door':
                o['kind'] = 'window'
    answers = [o for o in openings if o['kind'] == vocab.WINDOW]
    given = inputs(rows, openings, True)
    blind = inputs(rows, openings, False)
    damaged = [dict(o, sill=99., height=99., contour=[]) for o in openings]
    if inputs(rows, damaged, True) != given:
        raise ValueError('Утечка вертикали')
    if inputs(rows, [o for o in openings if o['kind'] != vocab.WINDOW], False) != blind:
        raise ValueError('Утечка окон')
    return dict(truth=answers, blind=blind, given=given)


def main():
    for source in ['kit', 'skr']:
        house = json.loads((VIEW / f'{source}.json').read_text())
        for glazed in [False, True]:
            case = DATA / (source + ('-glazed' if glazed else ''))
            case.mkdir(exist_ok=True, parents=True)
            data = prepare(house, glazed)
            if source == 'kit' and not glazed:
                data['spaces'] = house['rooms']
            for name, items in data.items():
                (case / f'{name}.json').write_text(json.dumps(items, allow_nan=False, indent=2))
            print(case.name, len(data['given']), 'rows;', len(data['truth']), 'openings')


if __name__ == '__main__':
    main()

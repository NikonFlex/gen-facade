"""Две интерпретации рабочих листов Jiri Lev, architect. Не строительные модели."""
import json
from collections import Counter

from tools.hybrid.fresh.envelope import collisions
from tools.hybrid.fresh.lev import DIR, LAYOUT, SHA, TOTALS
from tools.hybrid.fresh.rebuild import walls
from tools.hybrid.fresh.volume import VIEW, build_wall

# План 03, сечения 05 и 07. Для Cottage оставляем конфликт отметок конька.
STUD = .09
HEIGHT = 3.
RISE = {2: 2.188, 3: 2.353}
NAMES = {2: 'Tasmanian Homestead', 3: 'Tasmanian Cottage'}


def parts(wall, openings, inset):
    cuts = []
    for key, o in openings.items():
        if o['side'] != wall['id']:
            continue
        width = o['gap'] if o['gap'] is not None else o['unit'][0]
        cuts.append(dict(id=key, width=width / 1000, height=o['unit'][1] / 1000,
                         kind='window' if key.startswith('W') else 'door', rooms=[],
                         sill=(o['sill'] or 0) / 1000, offset=o['centre'] / 1000 - inset))
    config = dict(floor_to_floor=HEIGHT, wall_height=HEIGHT)
    for box in build_wall(config, wall, cuts, {}):
        if 'id' in box:
            box['schedule'] = openings[box['id']]
        yield box


def shell(number, openings):
    width, depth = (x / 1000 for x in TOTALS[number])
    names = [s[0] for s in LAYOUT[number]]
    segments = list(walls(0, (width, depth, STUD), names))
    boxes = [b for i, w in enumerate(segments) for b in parts(w, openings, STUD if i % 2 else 0)]
    if Counter(b['id'] for b in boxes if 'id' in b) != Counter(openings.keys()):
        raise ValueError('Потерян проём')
    conflicts = collisions(boxes)
    if any(conflicts.values()):
        raise ValueError(f'Коллизии {conflicts}')
    hip = dict(width=width, depth=depth, eave=HEIGHT, ridge=HEIGHT + RISE[number],
               type='hip', section=5 if number == 2 else 7,
               rise_alternative=2.333 if number == 3 else None)
    return dict(id=f'lev{number}', title=NAMES[number], levels=1, pitch=HEIGHT, height=HEIGHT,
                roof=hip, origin='schedule', sha256=SHA[number], family_id='lev-tasmanian',
                source=f'https://lev.au/go/tasmanian-house-{number}', stratum='design_wip',
                boxes=boxes, walls=segments, rooms=[])


def observations():
    data = json.loads((DIR / 'observations.json').read_text())
    for number in LAYOUT:
        obs = data[str(number)]
        if obs['sha256'] != SHA[number]:
            raise ValueError('Не совпала редакция')
        yield number, obs


def main():
    models = []
    for number, obs in observations():
        models.append(shell(number, obs['openings']))
        print(number, Counter(b['kind'] for b in models[-1]['boxes']))
    (VIEW / 'lev.json').write_text(json.dumps(models, allow_nan=False))


if __name__ == '__main__':
    main()

"""F11a. Изменение оболочки при добавлении веранды и ограждения."""
import csv
import json
from pathlib import Path

import shapely

from tools.hybrid.fresh import rebuild, skr, skr_site
from tools.hybrid.fresh.envelope import contact_pairs
from tools.hybrid.fresh.skr_site import DIR, EXTENT, INTERNAL, RETREAT, SPAN
from tools.hybrid.fresh.volume import VIEW, build_wall

TOP = skr.DEPTH - RETREAT
BOTTOM = TOP - SPAN
# От чистого пола +32,80. Плоскость террасы проведена по отметке +35,68.
CEILING, DECK, RAIL = 2.4, 2.88, 1.10
REPORT = Path('docs/hybrid/skr-wing.json')


def apron():
    for wall in rebuild.walls(0, (EXTENT, SPAN, rebuild.THICKNESS), ['VS', 'VE', 'VN', '-']):
        if wall['id'] == '-':
            continue
        for axis in ['1', '2']:
            wall['x'+axis] += skr.LENGTH
            wall['y'+axis] += BOTTOM
        yield wall


def obstruction(o, glass_base=DECK):
    if o['wall'] != 'E':
        return dict(wall=0., railing=0.)
    left, right = o['gap']
    base = o['level']*skr.PITCH + o['sill']
    rect = shapely.box(left, base, right, base + o['height'])
    low = shapely.box(BOTTOM, 0., TOP, DECK)
    upper = shapely.box(BOTTOM, glass_base, TOP, glass_base+RAIL)
    return dict(wall=round((low & rect).area/rect.area, 5),
                railing=round((upper & rect).area/rect.area, 5))


def remeasure(page, side):
    _, mid, base = skr_site.VIEWS[side]
    length = skr.DEPTH if side == 'E' else skr.LENGTH
    left = mid - length / 2 * skr.SCALE
    rectangles = [r for r in skr.frames(page) if r[0]>=left and r[2]<=2*mid-left]
    for level in (0, 1):
        frames = [skr_site.coordinates(r, (left, base), level) for r in rectangles]
        original = [r for r in frames if 0 < r[3] < skr.PITCH]
        if side == 'E' and level == 0:
            original = [r for r in original if r[1] < BOTTOM]
        for i, rect in enumerate(original, 1):
            yield f'{side}{level+1}.{i}', rect


def revised(old, edits):
    frames = {}
    for page in skr_site.pages('add-facades'):
        for side, (idx, _, _) in skr_site.VIEWS.items():
            if page.number == idx:
                frames.update(remeasure(page, side))
    if frames.keys() != {k for k in old if k not in INTERNAL and not k.startswith('W')}:
        raise ValueError('Не все видимые рамы основного объёма сопоставлены')
    result = {}
    for key, o in old.items():
        gap = edits[key]['gap']
        if key in INTERNAL:
            result[key] = dict(id=key, gap=gap, wall='E', level=0, kind='passage',
                               offset=sum(gap)/2, width=gap[1]-gap[0], sill=0., height=CEILING,
                               source='unknown_lintel')
        else:
            rect = frames.get(key, o['frame'])
            source = 'revised' if key in frames else 'assumed_west'
            updated = skr.compare(gap, rect)
            shift = 500 * (sum(rect[:2]) - sum(o['frame'][:2]))
            result[key] = dict(updated, id=key, level=o['level'], wall=o['wall'], kind=o['kind'],
                               source=source, frame_shift_mm=round(shift, 1))
    return result


def extension_parts(new):
    for wall in apron():
        key = wall['id']+'1.1'
        o = new[key]
        inset = rebuild.THICKNESS if wall['id']=='VE' else 0.
        cut = dict(o, offset=o['offset']-inset, rooms=[])
        config = dict(floor_to_floor=skr.PITCH, wall_height=CEILING)
        for part in build_wall(config, wall, [cut], {}):
            if 'id' in part:
                part['observation'] = o
            yield part
    yield dict(pos=[skr.LENGTH+EXTENT/2, (BOTTOM+TOP)/2, (CEILING+DECK)/2],
               size=[EXTENT, SPAN, DECK-CEILING], wall='roof', kind='deck', level=0)
    # Прозрачная поверхность для визуализации. Толщина условна.
    t = .015
    for y in [TOP-t/2, BOTTOM+t/2]:
        yield dict(pos=[skr.LENGTH+EXTENT/2, y, DECK+RAIL/2], size=[EXTENT, t, RAIL],
                   wall='side', kind='rail', level=1)
    yield dict(pos=[skr.LENGTH+EXTENT-t/2, (BOTTOM+TOP)/2, DECK+RAIL/2],
               size=[t, SPAN-2*t, RAIL], wall='edge', kind='rail', level=1)


def model(data, new):
    main = [w for level in range(2) for w in rebuild.walls(level)]
    base = [p for w in main for p in rebuild.parts(w, data) if p.get('id') not in INTERNAL]
    added = list(extension_parts(new))
    pieces = base + added
    ids = [b['id'] for b in pieces if 'id' in b]
    expected = (data.keys() - set(INTERNAL)) | new.keys()
    if set(ids) != expected or len(ids) != len(expected):
        raise ValueError('Потерян или продублирован наружный проём')
    if list(contact_pairs(pieces)):
        raise ValueError('Коллизия')
    return dict(main=base, wing=added, roof=rebuild.roof(), openings=len(ids))


def compare_east(old, updated):
    return {k: dict(before=obstruction(o), after=obstruction(updated[k]),
                    raised=obstruction(updated[k], DECK+.16),
                    kind=[o['kind'], updated[k]['kind']],
                    z=[[v['sill'], v['height']] for v in (o, updated[k])])
            for k, o in old.items() if o['wall']=='E'}


def report(old, data, updated, building):
    shifts = {k:o['frame_shift_mm'] for k,o in updated.items() if abs(o.get('frame_shift_mm',0))>5}
    visibility = compare_east(old, updated)
    changes = {k:d for k,d in data['revised'].items() if max(map(abs,d['delta_mm']))>5}
    return dict(site=data['site'], plan_changes=changes, frame_shifts_mm=shifts,
                east_projection=visibility, before=len(old), after=building['openings'],
                previous_west=[k for k in old if k.startswith('W')], passages=INTERNAL,
                new=data['new'], assumed_passage_height=CEILING, deck=DECK, railing=RAIL)


def main():
    old = skr_site.original()
    data = skr_site.measure()
    if json.loads(json.dumps(data)) != json.loads((DIR/'geometry.json').read_text()):
        raise ValueError('Кэш разметки расходится с листами')
    updated = revised(old, data['revised'])
    house = model(updated, data['new'])
    audit = report(old, data, updated, house)
    with skr_site.REGISTRY.open() as stream:
        links = {r['key']: r['url'] for r in csv.DictReader(stream, delimiter='\t')}
    house.update(audit=audit, source=rebuild.SOURCE, links=links)
    (VIEW/'wing.json').write_text(json.dumps(house, allow_nan=False))
    REPORT.write_text(json.dumps(audit, indent=2, allow_nan=False)+'\n')
    print(audit['before'], audit['after'], audit['frame_shifts_mm'], audit['east_projection'])


if __name__ == '__main__':
    main()

"""F9b. Покрытие по связям и сборкам, чувствительность к группировке в плоскости стены."""
import json
from collections import Counter
from statistics import median

import numpy

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects
from tools.hybrid.fresh.od_views import components, focus, load


def packets(cuts, gap):
    result = []
    for host in sorted({c['host'] for c in cuts}):
        rows = [c for c in cuts if c['host'] == host]
        bounds = numpy.array([c['bounds'] for c in rows])
        for group in components(bounds[:, [0, 2]], bounds[:, [3, 5]], gap):
            result.append(sorted(rows[i]['id'] for i in group))
    return sorted(result)


def compare(cut, fill):
    a, b = numpy.array([cut, fill])[:, [0, 2, 3, 5]]
    if any((v[:2] >= v[2:]).any() for v in (a, b)):
        raise ValueError('Вырожденный габарит')
    joint = numpy.minimum(a[2:], b[2:]) - numpy.maximum(a[:2], b[:2])
    overlap = numpy.prod(numpy.maximum(0., joint))
    total = sum(numpy.prod(v[2:] - v[:2]) for v in (a, b))
    return dict(mm=((b - a) * 1000).round(3).tolist(), iou=round(float(overlap/(total-overlap)), 6))


def relation(obj, cuts):
    if not obj['cuts']:
        return 'no_cut'
    if len(obj['cuts']) != 1 or len(obj['hosts']) != 1:
        return 'ambiguous'
    cut = cuts[obj['cuts'][0]]
    if cut['hosts'] != obj['hosts'] or cut['fills'] != [obj['id']]:
        return 'ambiguous'
    if not obj['main']:
        return 'outside'
    if 'bounds' not in cut or 'bounds' not in obj:
        return 'no_geometry'
    return obj['external_status']


def groups(links, data):
    nearby, _ = focus(data, 3.)
    raw, visible = set(data['ids']), set(nearby['ids'])
    parents = [v for v in links['assemblies'] if not v['direct']]
    outside = [a['id'] for a in parents if not visible.issuperset(a['leaves'])]
    missing = [a['id'] for a in parents if not raw.issuperset(a['leaves'])]
    return dict(containers=len(parents), incomplete_raw=missing, incomplete_focus=outside)


def records(links, result, kind):
    cuts = {v['id']: v for v in links['cuts']}
    items, selected = {}, []
    for obj in links['products']:
        if obj['kind'] != kind:
            continue
        category = relation(obj, cuts)
        item = dict(category=category, tag=obj['family'], external=obj['external_status'])
        items[obj['id']] = item
        if category != 'both_external':
            continue
        cut = cuts[obj['cuts'][0]]
        selected.append(cut)
        status = result[str(cut['id'])]['status']
        item.update(cut=cut['id'], contact=status, **compare(cut['bounds'], obj['bounds']))
    if len({c['id'] for c in selected}) != len(selected):
        raise ValueError('Повторная привязка')
    variants = {mm: packets(selected, mm / 1000) for mm in (1, 25, 100, 200)}
    return dict(items=items, packets=variants)


def summary(report):
    items = list(report['items'].values())
    products = [item for item in items if 'contact' in item]
    diff = [max(map(abs, o['mm'])) for o in products]
    tags = [o['tag'].lower() for o in items if o['category'] == 'no_cut']
    return dict(n=len(items), relations=Counter(o['category'] for o in items),
                flags=Counter(o['external'] for o in items),
                unlinked_skylight=sum(vocab.SKYLIGHT in t for t in tags),
                unlinked_gutter=sum(vocab.GUTTER in t for t in tags),
                main_external=len(products), contacts=Counter(o['contact'] for o in products),
                edge_mm=dict(median=median(diff), maximum=max(diff)) if products else None,
                min_iou=min((o['iou'] for o in products), default=None),
                packet_sizes={k: Counter(map(len, g)) for k, g in report['packets'].items()})


def audit(record):
    path = DIR / record['id']
    links, contacts = [json.loads(path.with_suffix(s).read_text())
                       for s in ('.links.json', '.contacts.json')]
    if not links['source'] == contacts['source'] == record['sha256']:
        raise ValueError('Другая редакция модели')
    main = contacts['result']
    kinds = ('IfcWindow', 'IfcDoor')
    details = {kind: records(links, main, kind) for kind in kinds}
    cuts = links['cuts']
    empty = [c['id'] for c in cuts if not c['fills']]
    output = dict(details, empty=empty, source=links['source'])
    path.with_suffix('.audit.json').write_text(json.dumps(output, allow_nan=False))
    return dict(source=links['source'], cuts=len(cuts), no_fill=len(empty),
                main=len(main), main_no_fill=sum(str(i) in main for i in empty),
                groups=groups(links, load(record)), spaces=len(links['spaces']),
                **{k: summary(v) for k, v in details.items()})


if __name__ == '__main__':
    report = {r['id']: audit(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name('opening-audit.json').write_text(text + '\n')
    for name, row in report.items():
        print(name, row)

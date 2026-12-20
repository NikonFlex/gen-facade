"""F30. Сопоставление фасадов из GLB и двух вложенных контуров на виде."""
import json

from shapely import union_all

from tools.hybrid.fresh import facades, measured_check, vocab
from tools.hybrid.fresh.lev import DIR, SHA
from tools.hybrid.fresh.reproduce import DOC, ROOT, digest


def round4(item):
    if isinstance(item, dict):
        return {k: round4(v) for k, v in item.items()}
    if isinstance(item, (list, tuple)):
        return [round4(v) for v in item]
    return round(item, 4) if isinstance(item, float) else item


def measure(ref, frame, kind):
    outer, inner = frame['lines']
    out = dict(
        kind=kind, block=ref, outer=facades.residual(outer, ref), inner=facades.residual(inner, ref)
    )
    if kind == vocab.WINDOW:
        fixed = ref[0], 900, ref[2], 2100
        out.update(
            fixed_outer=facades.residual(outer, fixed), fixed_inner=facades.residual(inner, fixed)
        )
    return out


def evaluate(views, parts, heads):
    for side, row in views.items():
        ref = {k: [v*1000 for v in union_all(p).bounds] for (k, s), p in parts.items() if s == side}
        found = [g['lines'][0] for g in row['frames']]
        mapping = facades.match(ref, found)
        width = row['datum']['length']
        row['match'] = mapping
        row['mirror'] = facades.match(ref, [facades.mirror(b, width) for b in found])
        row['marks'] = {k: measure(ref[k], row['frames'][i], heads[k]['kind'])
                        for k, i in mapping['pairs'].items()}
    return views


def run(key):
    import pymupdf

    n = int(key[-1])
    path = DIR/f'house{n}.pdf'
    source = ROOT/'measured'/(key+'.glb')
    report = json.loads((DOC/'measured-check.json').read_text())
    if digest(path) != SHA[n] or digest(source) != report[key]['sha256']:
        raise ValueError('Изменились исходники')
    size = measured_check.ENVELOPES[key][:2]
    with pymupdf.open(path) as doc:
        views = facades.extract(key, doc[3], size)
    _, parts, heads, _ = measured_check.read_geometry(*measured_check.parse(source), size)
    evaluate(views, parts, heads)
    return dict(pdf=SHA[n], glb=report[key]['sha256'], page=4,
                sides=views, summary=facades.summary(views))


if __name__ == '__main__':
    data = round4({k: run(k) for k in measured_check.ENVELOPES})
    (DOC/'facade-check.json').write_text(json.dumps(data, indent=2)+'\n')
    for key, entry in data.items():
        for side, v in entry['sides'].items():
            print(key, side, v['match'], 'mirror', len(v['mirror']['pairs']))
            for name, row in v['marks'].items():
                print(name, row['outer']['edges'], row['inner']['edges'])

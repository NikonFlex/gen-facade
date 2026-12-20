"""F7. Компактные развёртки результатов с явным разделением выбора и знания ответов."""
import copy
import json

from tools.hybrid.fresh.compare import polygon, references
from tools.hybrid.fresh.format_scores import read
from tools.hybrid.fresh.formats import digest, inputs
from tools.hybrid.fresh.volume import VIEW


def paths(results):
    for by_factor in results.values():
        for item in by_factor.values():
            yield item['path']
            for key in ('linear', 'glazing'):
                if key in item:
                    yield item[key]['worst']['path']
                    yield item[key]['best']['path']


def pack(groups, scores):
    results = {k: copy.deepcopy(v['factors']) for k, v in scores.items()
               if k.startswith(('mask', 'frame'))}
    used = list(paths(results))
    rows = []
    for i, group in enumerate(groups):
        ids = sorted({p[i] for p in used})
        items = group['variants']
        rows.append([[polygon(b) for b in items[j]['boxes']] for j in ids])
        for path in used:
            path[i] = ids.index(path[i])
    return dict(rows=rows, scores=results)


def page(path):
    groups, checksum = read(path)
    scores = json.loads((path / 'format-scores.json').read_text())
    raw = (path / 'truth.json').read_bytes()
    if scores['sha256'] != checksum or scores['truth'] != digest(raw):
        raise ValueError('Геометрия изменилась после оценки')
    truth = json.loads(raw)
    out = pack(groups, scores['scores'])
    out['total'] = scores['total']
    rows = json.loads((path / 'blind.json').read_text())
    for r in rows:
        references(r, truth)
    out['plan'] = rows
    return out


if __name__ == '__main__':
    data = {directory.name: page(directory) for directory in inputs()}
    (VIEW / 'formats.json').write_text(json.dumps(data, allow_nan=False))

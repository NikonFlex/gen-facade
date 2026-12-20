"""F10b. Сопоставление восстановленных областей и контактов с исходными полостями."""
import hashlib
import json
from collections import Counter

import shapely

from tools.hybrid.fresh.measure import f1, iou, matches
from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects
from tools.hybrid.fresh.od_strips import reconstruct


def incidence(data, predicted, targets):
    graph = [set() for _ in predicted]
    for z, spans in data['layers']:
        for left, right in spans:
            line = shapely.LineString([(left, z), (right, z)])
            truth = {j for j, t in enumerate(targets) if (line & t).length > .0001}
            for i, shape in enumerate(predicted):
                if (line & shape).length > .0001:
                    graph[i].update(truth)
    return graph


def tp(table, n, threshold):
    edges = [[j for j, value in enumerate(row) if value >= threshold-1e-10] for row in table]
    return matches(edges, n)


def score(data, targets, merge):
    return assess(data, targets, reconstruct(data, merge))


def assess(data, targets, predicted):
    graph = incidence(data, predicted, targets)
    counts = Counter(j for row in graph for j in row)
    table = [[iou(item, t) for t in targets] for item in predicted]
    observations = sum(len(v) for _, v in data['layers'])
    return dict(n=len(predicted), total=len(targets), observations=observations,
                slices=len(data['layers']), observed=len(counts),
                merge=sum(len(v)>1 for v in graph), split=sum(n>1 for n in counts.values()),
                merge_excess=sum(max(0, len(v)-1) for v in graph),
                split_excess=sum(n-1 for n in counts.values()),
                tp50=tp(table, len(targets), .5), tp75=tp(table, len(targets), .75))


def summarize(values, n):
    counts = Counter()
    for item in values:
        counts.update(item)
    for pct in (50, 75):
        k = counts[f'tp{pct}']
        counts[f'f{pct}'] = round(f1(counts['n'], k, counts['total']), 6)
        counts[f'p{pct}'] = round(k/counts['n'], 6) if counts['n'] else None
        counts[f'r{pct}'] = round(k/counts['total'], 6)
    return dict(counts, planes=n)


def checked(path, expected):
    text = path.with_suffix('.scan.json').read_bytes()
    key = json.loads(path.with_suffix('.scan-key.json').read_text())
    if key['source'] != expected or key['sha256'] != hashlib.sha256(text).hexdigest():
        raise ValueError('Другая редакция планов')
    return json.loads(text), key


def run(record):
    path = DIR / record['id']
    scans, key = checked(path, record['sha256'])
    voids = json.loads(path.with_suffix('.voids.json').read_text())
    if not key['source'] == voids['source'] == record['sha256']:
        raise ValueError('Другая редакция модели')
    targets = [[shapely.from_wkt(v['shape']) for v in voids['walls'][str(k)][1]['components']]
               for k in key['walls']]
    scores = {}
    for method, merge in [('separate', False), ('connected', True)]:
        scores[method] = {}
        for name, scan in scans.items():
            paired = zip(scan['walls'], targets, strict=True)
            data = [score(w, t, merge) for w, t in paired]
            scores[method][name] = summarize(data, scan['n'])
    return dict(source=record['sha256'], scan_sha256=key['sha256'], scores=scores)


if __name__ == '__main__':
    report = {r['id']: run(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name('opening-recovery.json').write_text(text + '\n')
    for name, result in report.items():
        print(name, result['scores']['connected']['double'])

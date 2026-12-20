"""D12. Изоляция генерации от сопоставления по дому."""
import json
from pathlib import Path

from tools.hybrid.fresh.bays import choose, corpus, features, fit
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import free, runs
from tools.hybrid.fresh.measure import evaluate, f1
from tools.hybrid.fresh.tables import export, group_targets

KINDS = ('varied', 'dense')
RULES = ('grid', 'split_3.0_1.2', 'split_4.2_1.8')


def train():
    from tools.hybrid.fresh.completion import PARAMS

    for source in KINDS:
        data = corpus(source, 4096, 783121)
        for method in ('direct', 'rank'):
            for seed in PARAMS['seeds']:
                yield source, method, seed, fit(data, method, seed)


def proposals(rows, nets):
    if any(row['windows'] for row in rows):
        raise ValueError('Окна раскрыты')
    rules = [free(r) for r in rows]
    for name in RULES:
        yield ('rule', name, 0, 'post'), [pool[name] for pool in rules]
    if not nets:
        return
    spans = [[hi-lo for lo, hi in runs(r)] for r in rows]
    x = features([v for group in spans for v in group])
    for source, method, seed, net in nets:
        scores = net(x).detach().split([len(group) for group in spans])
        for mode in ('post', 'pre'):
            result = [choose(r, s.numpy(), mode == 'pre')
                      for r, s in zip(rows, scores, strict=True)]
            yield (source, method, seed, mode), result


def compare(name, choices, groups, synthetic):
    total = sum(map(len, groups))
    keys = ['x50', 'x75'] if synthetic else ['x50', 'x75', 'mask50', 'mask75']
    cache = {}
    for (source, method, seed, mode), values in choices:
        n = sum(len(r['boxes']) for r in values)
        raw = sum(len(r['raw'])+r.get('rejected', 0) for r in values)
        misses = extras = 0
        hits = dict.fromkeys(keys, 0)
        for i, (row, group) in enumerate(zip(values, groups, strict=True)):
            boxes = row['boxes']
            misses += int(bool(group) and not boxes)
            extras += int(bool(boxes) and not group)
            key = i, tuple((b['offset'], b['width'], b['sill'], b['height']) for b in boxes)
            if key not in cache:
                cache[key] = {m: evaluate(boxes, group, m)[1] for m in keys}
            for m in keys:
                hits[m] += cache[key][m]
        yield dict(dataset=name, source=source, method=method, seed=seed, mode=mode,
                   total=total, n=n, discarded=raw-n, missed_rows=misses, extra_rows=extras,
                   fn75=total-hits['x75'], fp75=n-hits['x75'],
                   **{m: f1(n, hits[m], total) if m in hits else 'NA'
                      for m in ('x50', 'x75', 'mask50', 'mask75')})


def benchmark(generate):
    records = []
    for kind in KINDS:
        data = corpus(kind, 512, 783122)
        rows = [dict(length=x, edge=3., peak=3., doors=[], windows=[]) for x, _ in data]
        choices = list(generate(rows))
        records.extend(compare(kind, choices, [y for _, y in data], True))
    for path in inputs():
        rows = json.loads((path/'blind.json').read_text())
        choices = list(generate(rows))
        truth = json.loads((path/'truth.json').read_text())
        groups = group_targets(rows, truth)
        records.extend(compare(path.name, choices, groups, False))
    return records


def main():
    import torch

    from tools.hybrid.fresh.completion import PARAMS

    torch.set_num_threads(PARAMS['threads'])
    torch.use_deterministic_algorithms(True)
    nets = list(train())
    records = benchmark(lambda rows: proposals(rows, nets))
    export(records, Path('docs/hybrid/bays.tsv'))


if __name__ == '__main__':
    main()

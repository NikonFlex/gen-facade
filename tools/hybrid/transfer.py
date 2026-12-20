"""E3. Перенос фиксированных весов на варианты E2 без доступа к меткам."""
import json
from collections import Counter

import numpy

from tools.hybrid.core import Box, P
from tools.hybrid.data import load, rows
from tools.hybrid.e1 import OUT, f1
from tools.hybrid.e2 import NAMES, summarize
from tools.hybrid.learn import predict, rules, select
from tools.hybrid.synthetic import T, features


def house_choice(estimates, sizes):
    bounded = estimates.copy()
    bounded[..., 0] = numpy.clip(bounded[..., 0], 0, sizes)
    return int(select(bounded.sum(axis=0), sizes.sum(axis=0)))


def matrix(sheet, variants):
    result = []
    for row in rows(sheet, False):
        key = f'{row.side}/{row.floor}'
        result.append([features(row, [Box(*b) for b in variants[k].get(key, [])]) for k in NAMES])
    return numpy.asarray(result)


def choices(x):
    v = {name: NAMES[int(penalty.sum(axis=0).argmax())] for name, penalty in rules(x).items()}
    estimates = [predict(x, seed) for seed in T['seeds']]
    for name, est in zip(T['seeds'], estimates, strict=True):
        v[str(name)] = NAMES[house_choice(est, x[..., 4])]
    v['ensemble'] = NAMES[house_choice(numpy.mean(estimates, axis=0), x[..., 4])]
    return v


def metrics(records, name):
    s = summarize(records, name)
    tp, fp, fn = s['counts']
    s['wall_f1'] = f1((tp, fp, fn - sum(r['missing'] for r in records)))
    s['picks'] = Counter(r.get(name, name) for r in records)
    return s


def load_records(homes, hashes):
    e2 = json.loads((OUT / 'e2.json').read_text())
    if e2['hashes'] != hashes:
        raise ValueError('Изменились условия E2')
    records = json.loads((OUT / 'e2-rows.json').read_text())
    if [r['id'] for r in records] != [h.id for h in homes]:
        raise ValueError('Изменился порядок домов')
    return records


def main():
    import torch

    torch.set_num_threads(1)
    homes, _, hashes = load()
    records = load_records(homes, hashes)
    picks = [choices(matrix(h.sheet, r['variants'])) for h, r in zip(homes, records, strict=True)]
    rng = numpy.random.default_rng(P['seed'])
    shuffled = rng.permutation([p['ensemble'] for p in picks])
    for i, record in enumerate(records):
        picks[i].update(shuffle=str(shuffled[i]), random=str(rng.choice(NAMES)))
        record.update(picks[i])
    methods = ('grid', 'sparse', *picks[0], 'oracle')
    summary = {k: metrics(records, k) for k in methods}
    out = dict(summary=summary, choices={r['id']: p for r, p in zip(records, picks, strict=True)})
    (OUT / 'transfer.json').write_text(json.dumps(out, indent=2))
    for k, v in summary.items():
        print(k, round(v['f1'], 4), v['counts'], v['picks'])


if __name__ == '__main__':
    main()

"""E4. Совместный выбор целых стен с фиксированным множеством вариантов."""
import json
import tomllib
from pathlib import Path

import numpy

from genfacade import config
from genfacade.schema import Mode
from tools import dev_measure
from tools.hybrid.core import Box, P, count
from tools.hybrid.data import load, rows
from tools.hybrid.e1 import OUT
from tools.hybrid.e2 import NAMES, blind, coordinates, generate
from tools.hybrid.learn import predict, rules
from tools.hybrid.synthetic import T
from tools.hybrid.transfer import load_records, matrix, metrics

J = tomllib.loads(Path(__file__).with_suffix('.toml').read_text())


def pick(tp, n, truth, penalty):
    # Для фиксированной схемы и отношения q разность числителя и q·знаменателя
    # аддитивна по стенам. Перебираем все схемы, затем уточняем q.
    q = 0.
    gain = 2 * (tp[:, :, None] - penalty)
    for _ in range(J['max_steps']):
        value = gain - q * n[:, :, None]
        anchor = value.max(axis=1).sum(axis=0).argmax()
        choices = value[:, :, anchor].argmax(axis=1)
        idx = numpy.arange(len(choices)), choices
        denom = truth + n[idx].sum()
        if denom == 0:
            return 0., choices
        new = gain[(*idx, anchor)].sum() / denom
        if abs(new - q) < J['tolerance']:
            return float(new), choices
        q = new
    raise ArithmeticError('Нет сходимости при выборе стен')


def same_penalty(sheet, variants):
    result = []
    for wall in sheet.facades:
        prefix = f'{wall.side.index}/'
        geometry = [sorted((key, boxes) for key, boxes in variants[k].items()
                           if key.startswith(prefix)) for k in NAMES]
        result.append([[a != b for b in geometry] for a in geometry])
    return numpy.array(result, dtype=float)


def wall_totals(sheet, x, estimates):
    wall_ids = numpy.array([r.side for r in rows(sheet, False)])
    group = numpy.array([wall_ids == w.side.index for w in sheet.facades], dtype=float)
    n = x[..., 4]
    tp = numpy.clip(estimates[..., 0], 0, n)
    expected = estimates[..., 1].mean(axis=-1)
    return group @ tp, group @ n, group @ expected


def assignments(sheet, variants):
    x = matrix(sheet, variants)
    estimates = numpy.mean([predict(x, seed) for seed in T['seeds']], axis=0)
    tp, n, targets = wall_totals(sheet, x, estimates)
    mismatch = same_penalty(sheet, variants)
    denom = n + targets[:, None]
    local = numpy.divide(tp, denom, out=numpy.zeros_like(tp), where=denom > 0)
    plans = {'independent': local.argmax(axis=1)}
    for strength in [0., *J['penalties']]:
        _, choice = pick(tp, n, targets.sum(), mismatch * strength)
        plans[f'joint_{strength}'] = choice
    ids = numpy.array([r.side for r in rows(sheet, False)])
    group = numpy.array([ids == w.side.index for w in sheet.facades], dtype=float)
    utility = group @ rules(x)['saturated']
    for strength in [0., *J['penalties']]:
        value = utility[:, :, None] - mismatch * strength
        scheme = value.max(axis=1).sum(axis=0).argmax()
        plans[f'sat_{strength}'] = value[:, :, scheme].argmax(axis=1)
    return plans, n


def hits(variant, truth, prefix):
    return sum(count([Box(*b) for b in boxes], [Box(*b) for b in truth.get(key, [])])[0]
               for key, boxes in variant.items() if key.startswith(prefix))


def oracle(sheet, record, n):
    tp = numpy.array([[hits(record['variants'][k], record['truth'], f'{w.side.index}/')
                    for k in NAMES] for w in sheet.facades])
    costs = same_penalty(sheet, record['variants'])
    return {f'wall_oracle_{s}': pick(tp, n, record['total'], costs * s)[1]
            for s in [0., *J['penalties']]}


def assemble(pool, choice):
    result = pool[0].model_copy(deep=True)
    if len(choice) != len(result.facades):
        raise ValueError('Неполный набор стен')
    result.facades = [pool[j].facades[i].model_copy(deep=True) for i, j in enumerate(choice)]
    return result


def blind_pool(home, cfg):
    walls, plan = blind(home.sheet, cfg)
    task = dev_measure.task(walls, Mode.BLIND)
    pool = [generate(plan, k) for k in NAMES]
    return walls, task, pool


def evaluate(home, record, cfg, shuffled):
    walls, task, pool = blind_pool(home, cfg)
    variants = {k: coordinates(v) for k, v in zip(NAMES, pool, strict=True)}
    if json.loads(json.dumps(variants)) != record['variants']:
        raise ValueError(f'{home.id}: варианты отличаются от E2')
    picks, n = assignments(walls, variants)
    picks['shuffle'] = shuffled
    picks.update(oracle(walls, record, n))
    scores = {}
    for k, choice in picks.items():
        scores[k] = dev_measure.score(home.sheet, assemble(pool, choice), task)
        if scores[k]['tp'] + scores[k]['fn'] != record['total']:
            raise ValueError('Потеряны окна в знаменателе')
    return dict(id=home.id, scores=scores, missing=record['missing'],
                choices={k: [NAMES[i] for i in v] for k, v in picks.items()})


def permute(homes, records):
    decisions = [assignments(h.sheet, r['variants'])[0]['joint_0.0']
                 for h, r in zip(homes, records, strict=True)]
    sequence = numpy.random.default_rng(P['seed']).permutation(numpy.concatenate(decisions))
    return numpy.split(sequence, numpy.cumsum([len(d) for d in decisions])[:-1])


def main():
    import torch

    torch.set_num_threads(1)
    homes, _, hashes = load()
    cfg = config.load()
    records = load_records(homes, hashes)
    shuffled = permute(homes, records)
    result = [evaluate(h, r, cfg, shuffled[i]) for i, (h, r) in
              enumerate(zip(homes, records, strict=True))]
    summary = {k: metrics(result, k) for k in result[0]['scores']}
    for key, stats in summary.items():
        stats['picks'] = {name: sum(row['choices'][key].count(name) for row in result)
                          for name in NAMES}
    (OUT / 'joint.json').write_text(json.dumps(dict(summary=summary, rows=result), indent=2))
    print(summary)


if __name__ == '__main__':
    main()

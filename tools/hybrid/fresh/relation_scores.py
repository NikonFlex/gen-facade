"""D11. Один протокол для всех методов, без подбора по результату."""
import csv
import json
from pathlib import Path
from statistics import mean

import shapely
import torch

from tools.hybrid.fresh import relations
from tools.hybrid.fresh.anchors import paired_targets
from tools.hybrid.fresh.aperture_limits import local, project, record
from tools.hybrid.fresh.aperture_scores import baseline, export, score
from tools.hybrid.fresh.aperture_transfer import aggregate, apply, cases
from tools.hybrid.fresh.apertures import ROOT, sha
from tools.hybrid.fresh.completion import CONFIG, PARAMS, draw, excluded
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import clearance
from tools.hybrid.fresh.measure import shape
from tools.hybrid.fresh.relations import DIR, Model, datasets


def load():
    data = json.loads((DIR/'manifest.json').read_text())
    actual = [sha(Path(relations.__file__)), sha(CONFIG), sha(ROOT/'manifest.json')]
    if actual != [data[k] for k in ('code', 'config', 'data')]:
        raise ValueError('Изменились условия обучения')
    for run in data['runs']:
        path = DIR/run['file']
        if sha(path) != run['weights']:
            raise ValueError('Изменились веса')
        model = Model(run['method'])
        model.load_state_dict(torch.load(path, weights_only=True, map_location='cpu'))
        yield run, model.eval()


def shuffle_links(batch):
    x, _, valid = batch
    rng = torch.Generator().manual_seed(78313)
    # Меняется соседство, исходные признаки и порядок целей остаются на месте.
    altered = x.clone()
    for i, mask in enumerate(valid):
        altered[i, mask] = x[i, mask][torch.randperm(int(mask.sum()), generator=rng)]
    return altered


def predictions(nets, batch, hint):
    rules = baseline(batch, hint) | local(batch, hint)
    for name, pred in rules.items():
        known = name not in ('fixed', 'proportional')
        yield ('rule', name, 0, int(known)), pred
    links = shuffle_links(batch)
    for run, model in nets:
        for known in (0, 1):
            flags = torch.full_like(hint, bool(known), dtype=torch.bool)
            key = run['source'], run['method'], run['seed'], known
            yield key, model(batch, hint, flags)
            if run['method'] == 'graph':
                yield (key[0], 'shuffled', key[2], known), model(batch, hint, flags, links)


def variants(nets, data):
    batch, hint, caps = data
    mask = excluded(batch[2], hint)
    for key, raw in predictions(nets, batch, hint):
        adjusted = project(raw, caps)
        change = mask & ((adjusted-raw).abs().amax(dim=-1) > 1e-8)
        yield (*key, 0), raw, 0
        yield (*key, 1), adjusted, int(change.sum())


def project_score(rows, groups, pred):
    # Фиксированные непересекающиеся оси. Сопоставление по индексу проверяется против F14.
    truth = [o for group in groups for o in group]
    values, targets, records = [], [], []
    for hint, mat in enumerate(pred.tolist()):
        proposals = apply(rows, mat, hint)
        errors, kept = [], []
        for row, (g, i) in zip(proposals, group_indices(groups, hint), strict=True):
            group = g[:i]+g[i+1:] if i in range(len(g)) else g
            for box, target in zip(row['raw'], group, strict=True):
                if (box['offset'], box['width']) != (target['offset'], target['width']):
                    raise ValueError('Перемещение окна')
                errors.append(abs_edge(box, target))
                if not row['flags']:
                    kept.append(errors[-1])
                    values.append(shape(box, 'mask'))
                    targets.append(shape(target, 'mask'))
        records.append(dict(n=len(errors), mae=mean(errors), hint=truth[hint]['id'],
                            refused=sum(bool(v['flags']) for v in proposals),
                            count=len(kept), kept=kept))
    return finalize(records, values, targets)


def group_indices(groups, hint):
    for group in groups:
        yield group, hint
        hint -= len(group)


def abs_edge(o, t):
    low = o['sill']-t['sill']
    return (abs(low)+abs(low+o['height']-t['height']))*500


def finalize(records, values, targets):
    pos = 0
    areas = shapely.area(shapely.intersection(values, targets))
    iou = areas/(shapely.area(values)+shapely.area(targets)-areas)
    for r in records:
        n = r['count']
        for k in (50, 75):
            good = (iou[pos:pos+n]+1e-10 >= k/100).sum()
            r['f'+str(k)] = float(2*good/(n+r['n']))
        pos += n
    return aggregate(records)


def datasets_for_scores():
    for name, batch in datasets().items():
        if name in ('train', 'relative'):
            continue
        hint, _ = draw(batch[2], torch.Generator().manual_seed(783))
        yield name, (batch, hint, batch[0][:, :, 2]), None
    for path in inputs():
        rows = json.loads((path/'given.json').read_text())
        groups = paired_targets(rows, json.loads((path/'truth.json').read_text()))
        observed = [(o['sill'], o['sill']+o['height']) for g in groups for o in g]
        batch, hint = cases(rows, observed)
        limits = [clearance(r, w) for r in rows for w in r['windows']]
        caps = torch.tensor(limits, dtype=torch.double)
        yield path.name, (batch, hint, caps), (rows, groups)


def compare(records):
    with Path('docs/hybrid/aperture-limits.tsv').open() as f:
        ref = {(r['dataset'], r['method']): r for r in csv.DictReader(f, delimiter='\t')}
    for r in records:
        if r['source'] != 'rule' or r['dataset'] == 'relative_val':
            continue
        old = ref[r['dataset'], r['method']+('_limit' if r['limit'] else '')]
        for col in ('mae', 'worst', 'kept_mm', 'kept', 'total', 'refused', 'f50', 'f75'):
            if abs(float(old[col])-r[col]) > 1e-4:
                raise ValueError((r['dataset'], r['method'], col, old[col], r[col]))


@torch.no_grad()
def main():
    torch.set_num_threads(PARAMS['threads'])
    nets = list(load())
    records = []
    for name, data, source in datasets_for_scores():
        for key, pred, count in variants(nets, data):
            train, method, seed, hint, limit = key
            result = project_score(*source, pred) if source else score(*data[:2], pred)
            row = record(name, method, result, count)
            records.append(dict(**row, source=train, seed=seed, hint=hint, limit=limit))
        print(name, flush=True)
    compare(records)
    export(records, Path('docs/hybrid/relations.tsv'))


if __name__ == '__main__':
    main()

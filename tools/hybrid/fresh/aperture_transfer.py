"""F14. Неизменные веса на известных примерах F5. Отдельная матрица на каждый запрос."""
import json
from pathlib import Path
from statistics import mean

from tools.hybrid.fresh.anchors import paired_targets
from tools.hybrid.fresh.apertures import ROOT
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import violations
from tools.hybrid.fresh.identify import axes
from tools.hybrid.fresh.measure import evaluate, f1
from tools.hybrid.fresh.tables import export

REPORT = Path('docs/hybrid/aperture-transfer.tsv')


def cases(rows,answers):
    import torch

    plan = [[i,r['level'],r['pitch'],r['length'],o['offset'],o['width']]
            for i,r in enumerate(rows) for o in r['windows']]
    if len(plan)!=len(answers):
        raise ValueError('Число проёмов')
    n = len(answers)
    x = torch.tensor(plan,dtype=torch.float32).repeat(n,1,1)
    y = torch.zeros(n,n,2)
    hint = torch.arange(n)
    y[hint,hint] = torch.tensor(answers,dtype=torch.float32)
    return (x,y,torch.ones(n,n,dtype=torch.bool)),hint


def predictions(nets,rows,answers):
    from tools.hybrid.fresh.aperture_scores import estimates

    batch,hint = cases(rows,answers)
    return estimates(nets,batch,hint,negative=False)


def apply(rows,values,hint):
    out = [dict(raw=[],flags=[]) for _ in rows]
    for k,((i,j),(low,high)) in enumerate(zip(axes(rows),values,strict=True)):
        if k==hint:
            continue
        row = rows[i]
        b = dict(row['windows'][j],sill=low,height=high-low)
        out[i]['raw'].append(b)
        out[i]['flags'].extend(violations(row,b))
    for p in out:
        p['boxes'] = [] if p['flags'] else p['raw']
    return out


def without_hint(rows, groups, hint):
    i,j = axes(rows)[hint]
    targets = list(groups)
    targets[i] = groups[i][:j]+groups[i][j+1:]
    return targets, groups[i][j]


def trial(rows,groups,values,hint):
    proposals = apply(rows,values,hint)
    targets, sample = without_hint(rows, groups, hint)
    raw,kept = [],[]
    hits = dict(mask50=0,mask75=0)
    for proposal,group in zip(proposals,targets,strict=True):
        for b,t in zip(proposal['raw'],group,strict=True):
            if (b['offset'],b['width'])!=(t['offset'],t['width']):
                raise ValueError('Перемещение окна')
            low = b['sill']-t['sill']
            error = (abs(low)+abs(low+b['height']-t['height']))*500
            raw.append(error)
            if not proposal['flags']:
                kept.append(error)
        for key in hits:
            hits[key] += evaluate(proposal['boxes'],group,key)[1]
    if len(raw)!=len(values)-1:
        raise ValueError('Число скрытых целей')
    f = {k:f1(len(kept),v,len(raw)) for k,v in hits.items()}
    return dict(mae=mean(raw),refused=sum(bool(p['flags']) for p in proposals),
                kept=kept,n=len(raw),hint=sample['id'],f50=f['mask50'],f75=f['mask75'])


def aggregate(records):
    worst = max(records,key=lambda t:t['mae'])
    kept = [v for r in records for v in r['kept']]
    means = {k:mean(r[k] for r in records) for k in ('mae','f50','f75')}
    return dict(**means,worst=worst['mae'],example=worst['hint'],
                kept=len(kept),kept_mm=mean(kept) if kept else None,
                total=sum(r['n'] for r in records),refused=sum(r['refused'] for r in records))


def compare(old,result):
    fields = dict(mean_mm='mae', max_mm='worst',f50='f50',f75='f75',
                  kept='kept',required='total',refused_rows='refused')
    for k,v in fields.items():
        if abs(old[k]-result[v])>1.e-3:
            raise ValueError(f'Расхождение с F5 {k} {old[k]} и {result[v]}')


def observations(path):
    rows = json.loads((path/'given.json').read_text())
    groups = paired_targets(rows,json.loads((path/'truth.json').read_text()))
    observed = [(o['sill'],o['sill']+o['height']) for g in groups for o in g]
    return rows, groups, observed


def assess(nets,path,old):
    rows, groups, observed = observations(path)
    pred = predictions(nets,rows,observed)
    output = {}
    for key,mat in pred.items():
        records = [trial(rows,groups,values,hint) for hint,values in enumerate(mat.tolist())]
        results = aggregate(records)
        if key in ['fixed','proportional','copy']:
            compare(old[key],results)
        output[key] = dict(pred=mat.tolist(),trials=records)
        yield dict(dataset=path.name,method=key,**results)
    (ROOT/f'{path.name}.json').write_text(json.dumps(output,allow_nan=False))


def main():
    from tools.hybrid.fresh.aperture_scores import models

    nets,_ = models()
    old = json.loads((ROOT.parent/'hints.json').read_text())
    results = [r for p in inputs() for r in assess(nets,p,old[p.name])]
    export(results,REPORT)


if __name__ == '__main__':
    main()

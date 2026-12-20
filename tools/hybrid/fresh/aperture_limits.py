"""F14b. Вертикальная проекция на допустимую область. Оси и ширина фиксированы."""
from pathlib import Path

import torch

from tools.hybrid.fresh.aperture_scores import (
    baseline,
    estimates,
    export,
    models,
    sampled_batch,
    score,
)
from tools.hybrid.fresh.aperture_transfer import aggregate, cases, observations, trial
from tools.hybrid.fresh.completion import excluded
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import clearance
from tools.hybrid.fresh.tables import MIN_HEIGHT

REPORT = Path('docs/hybrid/aperture-limits.tsv')


def project(values,caps):
    low,top = values.double().unbind(-1)
    ceiling = caps.double()
    last = (ceiling-MIN_HEIGHT).clamp(min=0)
    bottom = low.clamp(min=0).minimum(last)
    upper = top.clamp(min=MIN_HEIGHT).minimum(ceiling)
    # При нарушении порядка минимум лежит на top = bottom + MIN_HEIGHT.
    joint = ((low+top-MIN_HEIGHT)/2).clamp(min=0).minimum(last)
    overlap = bottom+MIN_HEIGHT>upper
    adjusted = torch.stack([torch.where(overlap,joint,bottom),
                            torch.where(overlap,joint+MIN_HEIGHT,upper)],dim=-1)
    return torch.where((ceiling>=MIN_HEIGHT)[...,None],adjusted,values.double())


def local(batch,hint):
    x,_,_ = batch
    ref = x[torch.arange(len(x)),hint,None,:]
    close = (x[:,:,5]-ref[:,:,5]).abs()<=.1000002
    methods = baseline(batch,hint)
    return {key:torch.where((close & (x[:,:,i]==ref[:,:,i]))[:,:,None],
                            methods['copy'],methods['proportional'])
            for i,key in enumerate(['row','floor'])}


def record(dataset,name,results,change):
    return dict(dataset=dataset,method=name,changed=change,**{
        k:results[k] for k in ('mae','worst','kept_mm','kept','total','refused','f50','f75')})


def variants(nets,batch,hint,caps):
    mask = excluded(batch[2],hint)
    if (caps.expand_as(mask)[mask]<MIN_HEIGHT).any():
        raise ValueError('Для части осей нет допустимого положения')
    methods = estimates(nets,batch,hint,negative=False)|local(batch,hint)
    for name,pred in methods.items():
        adjusted = project(pred,caps)
        change = mask & ((adjusted-pred).abs().amax(dim=-1)>1.e-8)
        yield name,pred,0
        yield name+'_limit',adjusted,int(change.sum())


def synthetic(nets,manifest,source):
    batch, hint = sampled_batch(manifest, source)
    for name,pred,change in variants(nets,batch,hint,batch[0][:,:,2]):
        yield record(source,name,score(batch,hint,pred),change)


def measured_batch(path):
    rows, groups, observed = observations(path)
    batch,hint = cases(rows,observed)
    caps = torch.tensor([clearance(r,w) for r in rows for w in r['windows']],dtype=torch.double)
    return rows, groups, batch, hint, caps


def transfer(nets,path):
    rows, groups, batch, hint, caps = measured_batch(path)
    for name,pred,change in variants(nets,batch,hint,caps):
        records = [trial(rows,groups,values,i) for i,values in enumerate(pred.tolist())]
        yield record(path.name,name,aggregate(records),change)


def benchmark(nets, manifest):
    results = [r for s in ['validation','shift'] for r in synthetic(nets,manifest,s)]
    for path in inputs():
        results.extend(transfer(nets,path))
        print(path.name,flush=True)
    return results


def main():
    export(benchmark(*models()), REPORT)


if __name__ == '__main__':
    main()

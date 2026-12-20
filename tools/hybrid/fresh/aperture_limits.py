"""F14b. Вертикальная проекция на допустимую область. Оси и ширина фиксированы."""
import json
from pathlib import Path

import torch

from tools.hybrid.fresh.anchors import paired_targets
from tools.hybrid.fresh.aperture_scores import baseline, estimates, export, models, score
from tools.hybrid.fresh.aperture_transfer import aggregate, cases, trial
from tools.hybrid.fresh.apertures import ROOT
from tools.hybrid.fresh.completion import draw, excluded, read
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import clearance

MIN_HEIGHT = .3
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
    batch = read(ROOT/f'{source}.npz',manifest['splits'][source]['sha256'])
    hint,_ = draw(batch[2],torch.Generator().manual_seed(783))
    for name,pred,change in variants(nets,batch,hint,batch[0][:,:,2]):
        yield record(source,name,score(batch,hint,pred),change)


def transfer(nets,path):
    rows = json.loads((path/'given.json').read_text())
    groups = paired_targets(rows,json.loads((path/'truth.json').read_text()))
    observed = [(o['sill'],o['sill']+o['height']) for g in groups for o in g]
    batch,hint = cases(rows,observed)
    caps = torch.tensor([clearance(r,w) for r in rows for w in r['windows']],dtype=torch.double)
    for name,pred,change in variants(nets,batch,hint,caps):
        records = [trial(rows,groups,values,i) for i,values in enumerate(pred.tolist())]
        yield record(path.name,name,aggregate(records),change)


def main():
    nets,manifest = models()
    results = [r for s in ['validation','shift'] for r in synthetic(nets,manifest,s)]
    for path in inputs():
        results.extend(transfer(nets,path))
        print(path.name,flush=True)
    export(results,REPORT)


if __name__ == '__main__':
    main()

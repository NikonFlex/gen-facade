"""Проверяемая накладка на испытания F5. Для просмотра берём первый запуск."""
import csv
import json
from statistics import mean

import torch

from tools.hybrid.fresh.anchors import paired_targets
from tools.hybrid.fresh.aperture_limits import variants
from tools.hybrid.fresh.aperture_transfer import apply, cases
from tools.hybrid.fresh.compare import polygon
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import clearance
from tools.hybrid.fresh.identify import axes
from tools.hybrid.fresh.measure import score
from tools.hybrid.fresh.volume import VIEW
from tools.hybrid.fresh.width_scores import REPORT, controls

KEYS = ['set_14_hint','set_14_hint_limit','inference_14_hint','masked_14_hint','permuted_14_hint']


def item(rows,groups,values,hint):
    proposed=apply(rows,values,hint)
    i,j=axes(rows)[hint]
    targets=list(groups)
    targets[i]=groups[i][:j]+groups[i][j+1:]
    result=score([dict(net=p) for p in proposed],targets,'given')['results']['net']
    shapes=[dict(accepted=list(map(polygon,p['boxes'])),raw=len(p['raw']),trim=[],
                 rejected=[] if p['boxes'] else list(map(polygon,p['raw']))) for p in proposed]
    return result,shapes


def verify(section,reference):
    for k in KEYS:
        items=[p['methods'][k][0] for p in section]
        results=dict(mae=mean(t['mae_mm'] for t in items),kept=sum(t['n'] for t in items),
                     refused=sum(t['refused_rows'] for t in items),
                     f75=mean(t['mask75']['f1'] for t in items),
                     f50=mean(t['mask50']['f1'] for t in items))
        if any(abs(v-float(reference[k][m]))>1.e-6 for m,v in results.items()):
            raise ValueError(f'Отображение не совпадает с таблицей для {k}')


def page(path,nets):
    rows=json.loads((path/'given.json').read_text())
    groups=paired_targets(rows,json.loads((path/'truth.json').read_text()))
    windows=[w for group in groups for w in group]
    batch,hint=cases(rows,[(w['sill'],w['sill']+w['height']) for w in windows])
    caps=torch.tensor([clearance(r,w) for r in rows for w in r['windows']],dtype=torch.double)
    section=[dict(hint=o['id'],methods={}) for o in windows]
    for key,pred,_ in variants(nets,batch,hint,caps):
        if key in KEYS:
            for i,values in enumerate(pred.tolist()):
                section[i]['methods'][key]=item(rows,groups,values,i)
    return section


def main():
    nets,_=controls()
    sections={}
    with REPORT.open() as stream:
        table=list(csv.DictReader(stream,delimiter='\t'))
    for path in inputs():
        data=page(path,{k:v for k,v in nets.items() if k.endswith('_14')})
        verify(data,{r['method']:r for r in table if r['dataset']==path.name})
        sections[path.name]=data
    (VIEW/'learning.json').write_text(json.dumps(sections,allow_nan=False,separators=(',',':')))


if __name__ == '__main__':
    main()

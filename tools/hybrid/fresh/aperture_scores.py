"""F14. Общий прогон без обучения на известной и альтернативной синтетике."""
import csv
import json
from pathlib import Path

import torch

from tools.hybrid.fresh import completion
from tools.hybrid.fresh.apertures import ROOT, sha
from tools.hybrid.fresh.completion import PARAMS, REFERENCE, Network, encode, excluded, read

REPORT = Path('docs/hybrid/apertures.tsv')
TOL_M = 1.e-6  # Граница IoU. Входные расстояния хранятся как float32.


def models():
    torch.set_num_threads(PARAMS['threads'])
    run = json.loads((ROOT/'fit.json').read_text())
    if run['training']!=sha(Path(completion.__file__)) or run['config']!=sha(completion.CONFIG):
        raise ValueError('Другой код или настройки обучения')
    result = {}
    for trial in run['runs']:
        path = ROOT/trial['file']
        if sha(path)!=trial['sha256']:
            raise ValueError('Подмена весов')
        kind,seed = trial['model'],trial['seed']
        net = Network(kind)
        net.load_state_dict(torch.load(path,weights_only=True,map_location='cpu'))
        result[kind+'_'+str(seed)] = net.eval()
    if len(result)!=len(PARAMS['models'])*len(PARAMS['seeds']):
        raise ValueError('Не все запуски на месте')
    return result, run['dataset']


def shuffled(batch,hint):
    x,y,v = batch
    i = torch.arange(len(x))
    other = y.clone()
    other[i,hint] = y[i,hint].roll(1,0)
    return x,other,v


def baseline(batch,hint):
    x,y,_ = batch
    fixed = torch.tensor(REFERENCE).expand_as(y)
    prop = x[:,:,2,None]*torch.tensor([.3,.75])
    copy = y[torch.arange(len(x)),hint,None,:].expand_as(y)
    return dict(fixed=fixed,proportional=prop,copy=copy,half=(fixed+copy)*.5)


@torch.no_grad()
def estimates(nets,batch,hint,negative=True):
    out = baseline(batch,hint)
    for condition in (['none','hint','shuffle'] if negative else ['none','hint']):
        inputs = shuffled(batch,hint) if condition=='shuffle' else batch
        known = torch.full((len(hint),),condition!='none')
        data = encode(inputs,hint,known)
        for name,net in nets.items():
            out[name+'_'+condition] = net(data,batch[2])
    return out


def accepted(x,pred,mask):
    low,top = pred.unbind(-1)
    bad = mask & ((low<0)|(top<=low)|(top>x[:,:,2]))
    failures = torch.zeros((len(x),8),dtype=torch.int64)
    index = x[:,:,0].long()
    failures.scatter_add_(1,index,bad.long())
    keep = mask & (failures.gather(1,index)==0)
    return keep,int((failures>0).sum())


def score(batch,hint,pred):
    x,y,valid = batch
    pred,y = pred.double(),y.double()
    mask = excluded(valid,hint)
    keep,refused = accepted(x,pred,mask)
    error = (pred-y).abs().mean(dim=-1).double()*1000
    per_house = (error*mask).sum(dim=1)/mask.sum(dim=1)
    # X и ширина фиксированы. При непересекающихся плановых проёмах других пар нет.
    overlap = (torch.minimum(pred[:,:,1],y[:,:,1])-torch.maximum(pred[:,:,0],y[:,:,0])).clamp(min=0)
    union = (pred[:,:,1]-pred[:,:,0])+(y[:,:,1]-y[:,:,0])-overlap
    denominator = keep.sum(dim=1)+mask.sum(dim=1)
    hits = {}
    for level in [50,75]:
        tp = (keep & (overlap+TOL_M>=level/100*union)).sum(dim=1)
        hits['f'+str(level)] = float((2*tp.double()/denominator).mean())
    return dict(mae=float(per_house.mean()),worst=float(per_house.max()),
                kept_mm=float(error[keep].mean()) if keep.any() else None,
                kept=int(keep.sum()),total=int(mask.sum()),refused=refused,**hits)


def synthetic(nets,manifest,source):
    batch = read(ROOT/f'{source}.npz',manifest['splits'][source]['sha256'])
    hint,_ = completion.draw(batch[2],torch.Generator().manual_seed(783))
    if not torch.equal(batch[2].int(),batch[2].int().cummin(dim=1).values):
        raise ValueError('Нарушена плотность маски')
    for name,pred in estimates(nets,batch,hint).items():
        yield dict(dataset=source,method=name,**score(batch,hint,pred))


def export(rows,path):
    with path.open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0],delimiter='\t',lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in row.items()})


def main():
    nets,manifest = models()
    results = [r for s in ['validation','shift'] for r in synthetic(nets,manifest,s)]
    export(results,REPORT)


if __name__ == '__main__':
    main()

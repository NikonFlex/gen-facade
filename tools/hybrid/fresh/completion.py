"""F14. Из одной показанной пары отметок в остальные, независимый учебный стенд."""
import json
import tomllib
from pathlib import Path

import numpy
import torch
from torch import nn

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.apertures import ROOT, sha

CONFIG = Path(__file__).with_suffix('.toml')
PARAMS = tomllib.loads(CONFIG.read_text())
FEATURES = 13
REFERENCE = (.9,2.1)


def read(path,checksum):
    if sha(path)!=checksum:
        raise ValueError('Изменились данные обучения')
    with numpy.load(path,allow_pickle=False) as data:
        return tuple(torch.from_numpy(data[k]) for k in ('x','y','valid'))


def excluded(valid,hint):
    return valid & (torch.arange(valid.size(1))[None,:]!=hint[:,None])


def loss(pred,target,mask):
    absolute = (pred-target).abs().mean(dim=-1)
    return ((absolute*mask).sum(dim=1)/mask.sum(dim=1)).mean()


def encode(batch,hint,known):
    x,y,valid = batch
    house = torch.arange(len(x))
    if not valid[house,hint].all():
        raise ValueError('Нет такого проёма')
    row,level,pitch,length,offset,width = x.unbind(-1)
    r,f,_,_,_,w = x[house,hint,None,:].unbind(-1)
    # Единственное чтение высот. Ни остальные наблюдения, ни их порядок не нужны.
    bottom,head = y[house,hint,None,:].unbind(-1)
    ones = torch.ones_like(row)
    q = known[:,None].float()
    columns = [level,pitch-3.,length/12.,(offset/length.clamp(min=.1)-.5).abs(),width-1.2,
               q*ones,q*f*ones,q*(w-1.2)*ones,q*(bottom-.9)*ones,q*(head-2.1)*ones,
               q*(level==f),q*(row==r),q*(width-w).abs()]
    return torch.stack(columns,dim=-1)*valid[:,:,None]


class Network(nn.Module):
    def __init__(self,kind):
        super().__init__()
        size = PARAMS['hidden']
        self.kind = kind
        if kind == 'linear':
            self.output = nn.Linear(FEATURES,2)
        elif kind in (vocab.POINT_MODEL,'set'):
            self.stem = nn.Sequential(nn.Linear(FEATURES,size),nn.SiLU())
            n = size*2 if kind=='set' else size
            self.output = nn.Sequential(nn.Linear(n,size),nn.SiLU(),nn.Linear(size,2))
        else:
            raise ValueError('Неизвестный метод')
        self.register_buffer('reference',torch.tensor(REFERENCE))

    def forward(self,data,valid):
        hidden = data if self.kind=='linear' else self.stem(data)
        if self.kind=='set':
            weights = valid[:,:,None].float()
            context = (hidden*weights).sum(dim=1,keepdim=True)/weights.sum(dim=1,keepdim=True)
            hidden = torch.cat((hidden,context.expand_as(hidden)),dim=-1)
        return self.reference+self.output(hidden)


def draw(valid,rng):
    index = (valid.sum(dim=1)*torch.rand(len(valid),generator=rng)).long()
    known = torch.rand(len(valid),generator=rng) < PARAMS['known']
    return index,known


def epoch(net,opt,data,rng):
    order = torch.randperm(len(data[0]),generator=rng)
    running = 0.
    for ids in order.split(PARAMS['batch']):
        batch = tuple(t[ids] for t in data)
        _,target,valid = batch
        hint,known = draw(valid,rng)
        pred = net(encode(batch,hint,known),valid)
        error = loss(pred,target,excluded(valid,hint))
        opt.zero_grad(set_to_none=True)
        error.backward()
        opt.step()
        running += error.item()*len(ids)
    return running*1000/len(order)


def fit(kind,seed,data):
    torch.manual_seed(seed)
    rng = torch.Generator().manual_seed(seed+5000)
    net = Network(kind)
    opt = torch.optim.AdamW(net.parameters(),lr=PARAMS['lr'],weight_decay=PARAMS['decay'])
    history = [epoch(net,opt,data,rng) for _ in range(PARAMS['epochs'])]
    path = ROOT/f'{kind}-{seed}.pt'
    torch.save(net.state_dict(),path)
    print(path.name, round(history[0],2),round(history[-1],2),flush=True)
    return dict(model=kind,seed=seed,params=sum(p.numel() for p in net.parameters()),
                train_mm=history,file=path.name,sha256=sha(path))


def main():
    torch.set_num_threads(PARAMS['threads'])
    torch.use_deterministic_algorithms(True)
    manifest = json.loads((ROOT/'manifest.json').read_text())
    if manifest['generator']!=sha(Path(__file__).with_name('apertures.py')):
        raise ValueError('Обновите генератор')
    data = read(ROOT/'train.npz',manifest['splits']['train']['sha256'])
    runs = [fit(kind,s,data) for kind in PARAMS['models'] for s in PARAMS['seeds']]
    result = dict(training=sha(Path(__file__)),config=sha(CONFIG),torch=torch.__version__,
                  dataset=manifest,runs=runs)
    (ROOT/'fit.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__ == '__main__':
    main()

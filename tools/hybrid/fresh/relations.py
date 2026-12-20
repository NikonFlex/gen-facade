"""D11. Согласованный эксперимент с разными способами обмена признаками."""
import json
from pathlib import Path

import torch
from torch import nn

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.apertures import ROOT, sha
from tools.hybrid.fresh.completion import (
    CONFIG,
    FEATURES,
    PARAMS,
    REFERENCE,
    draw,
    encode,
    excluded,
    loss,
    read,
)

DIR = ROOT.parent/'day'/'relations'
METHODS = ('point', 'set', 'graph')
COUNT = 4096


def grouped(values, group, valid):
    same = (group[:, :, None] == group[:, None, :]) & valid[:, None, :]
    weights = same.float()
    return torch.bmm(weights/weights.sum(-1, keepdim=True).clamp(min=1), values)


def alternate(batch, seed):
    x, _, valid = batch
    rng = torch.Generator().manual_seed(seed)
    style = torch.rand((len(x), 2), generator=rng)
    floor = torch.rand((len(x), 2), generator=rng).gather(1, x[:, :, 1].long())
    offset = .4*(floor-.5)
    width = x[:, :, 5:6]
    relative = (width-grouped(width, x[:, :, 0], valid)).squeeze(-1).clamp(-.75, .75)
    low = .60+.40*style[:, :1]+offset-.60*relative
    head = (2.05+.35*style[:, 1:]+offset).minimum(x[:, :, 2]-.1)
    y = torch.stack([low.clamp(min=.05), head], -1)*valid[:, :, None]
    if ((head-low < .3) & valid).any():
        raise ValueError('Недостаточная высота')
    return x, y, valid


def datasets():
    manifest = json.loads((ROOT/'manifest.json').read_text())
    data = {k: read(ROOT/f'{k}.npz', v['sha256']) for k, v in manifest['splits'].items()}
    data['train'] = tuple(v[:COUNT] for v in data['train'])
    data['relative'] = alternate(data['train'], 78311)
    data['relative_val'] = alternate(data['validation'], 78312)
    return data


class Model(nn.Module):
    def __init__(self, kind):
        super().__init__()
        if kind not in METHODS:
            raise ValueError('Неизвестный метод')
        self.kind = kind
        h = PARAMS['hidden']
        self.stem = nn.Sequential(nn.Linear(FEATURES, h), nn.SiLU())
        self.out = nn.Sequential(nn.Linear(h, h), nn.SiLU(), nn.Linear(h, 2))
        self.register_buffer('ref', torch.tensor(REFERENCE))

    def forward(self, batch, hint, known, links=None):
        x, _, valid = batch
        z = self.stem(encode(batch, hint, known))
        if self.kind == vocab.POINT_MODEL:
            return self.ref+self.out(z)
        group = x if links is None else links
        local, context = z.chunk(2, dim=-1)
        if self.kind == 'graph':
            wall, floor, context = context.split([4, 4, 8], dim=-1)
            local = torch.cat([local, grouped(wall, group[:, :, 0], valid),
                               grouped(floor, group[:, :, 1], valid)], dim=-1)
        mask = valid[:, :, None]
        shared = (context*mask).sum(1, keepdim=True)/mask.sum(1, keepdim=True)
        return self.ref+self.out(torch.cat([local, shared.expand_as(context)], dim=-1))


def update_model(opt, error):
    opt.zero_grad(set_to_none=True)
    error.backward()
    opt.step()


def fit(data, seed, method):
    torch.manual_seed(seed)
    rng = torch.Generator().manual_seed(seed+5000)
    net = Model(method)
    opt = torch.optim.AdamW(net.parameters(), lr=PARAMS['lr'], weight_decay=PARAMS['decay'])
    history = []
    for _ in range(PARAMS['epochs']):
        running = 0.
        for ids in torch.randperm(len(data[0]), generator=rng).split(PARAMS['batch']):
            batch = tuple(t[ids] for t in data)
            hint, known = draw(batch[2], rng)
            error = loss(net(batch, hint, known), batch[1], excluded(batch[2], hint))
            update_model(opt, error)
            running += error.item()*len(ids)
        history.append(running*1000/len(data[0]))
    return net, history


def main():
    torch.set_num_threads(PARAMS['threads'])
    torch.use_deterministic_algorithms(True)
    data = datasets()
    DIR.mkdir(exist_ok=True, parents=True)
    records = []
    for source in ('train', 'relative'):
        for seed in PARAMS['seeds']:
            for method in METHODS:
                net, history = fit(data[source], seed, method)
                path = DIR/f'{source}-{seed}-{method}.pt'
                torch.save(net.state_dict(), path)
                print(path.name, round(history[-1], 2), flush=True)
                records.append(dict(source=source, method=method, seed=seed, history=history,
                                    weights=sha(path), file=path.name))
    report = dict(code=sha(Path(__file__)), config=sha(CONFIG), runs=records,
                  data=sha(ROOT/'manifest.json'), torch=torch.__version__)
    (DIR/'manifest.json').write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    main()

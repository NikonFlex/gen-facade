"""E3. Оценка TP и числа целевых окон без доступа к реальным данным."""
import json

import numpy as np
import torch
from torch import nn

from tools.hybrid.data import digest
from tools.hybrid.e1 import OUT
from tools.hybrid.e2 import NAMES
from tools.hybrid.synthetic import T


def build(dim):
    width = T['hidden']
    return nn.Sequential(nn.Linear(dim, width), nn.SiLU(), nn.Linear(width, width),
                         nn.SiLU(), nn.Linear(width, 2), nn.Softplus())


def train(data, seed):
    torch.manual_seed(seed)
    batch = torch.from_numpy(data.reshape(-1, data.shape[-1]))
    x, y = batch[:, :-2], batch[:, -2:]
    mu, sigma = x.mean(0), x.std(0).clamp_min(1e-6)
    x = (x - mu) / sigma
    net = build(x.shape[1])
    opt = torch.optim.AdamW(net.parameters(), lr=T['lr'])
    history = []
    for _ in range(T['epochs']):
        for idx in torch.randperm(len(x)).split(T['batch']):
            loss = nn.functional.mse_loss(net(x[idx]), y[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
        with torch.no_grad():
            history.append(nn.functional.mse_loss(net(x), y).item())
    torch.save(dict(weights=net.state_dict(), mu=mu, sigma=sigma),
               OUT / f'rooms-{seed}.pt')
    return history


@torch.no_grad()
def predict(x, seed):
    state = torch.load(OUT / f'rooms-{seed}.pt', map_location='cpu', weights_only=True)
    net = build(x.shape[-1])
    net.load_state_dict(state['weights'])
    z = torch.as_tensor(x, dtype=torch.float32)
    return net.eval()((z - state['mu']) / state['sigma']).numpy()


def expected(estimates, sizes):
    tp = np.clip(estimates[..., 0], 0, sizes)
    total = estimates[..., 1].mean(axis=-1, keepdims=True)
    denom = total + sizes
    return np.divide(2 * tp, denom, out=np.zeros_like(tp, dtype=float), where=denom > 0)


def select(estimates, sizes):
    return expected(estimates, sizes).argmax(axis=-1)


def rules(x):
    delta = abs(x[..., 5] - np.mean(T['train_span']))
    return {'linear': -delta, 'saturated': -np.minimum(delta, np.ptp(T['train_span']) / 2)}


def indices(x, ys):
    sizes = x[..., 4]
    rng = np.random.default_rng(T['seed'])
    estimates = [predict(x, seed) for seed in T['seeds']]
    avg = np.mean(estimates, axis=0)
    first = np.zeros(len(x), dtype=int)
    picks = {'grid': first, 'sparse': first + NAMES.index('sparse'),
             'random': rng.integers(len(NAMES), size=len(x)),
             **{k: v.argmax(-1) for k, v in rules(x).items()}}
    for seed, y in zip(T['seeds'], estimates, strict=True):
        picks[str(seed)] = select(y, sizes)
    picks['ensemble'] = select(avg, sizes)
    picks['shuffle'] = rng.permutation(picks['ensemble'])
    picks['oracle'] = select(ys, sizes)
    return picks


def evaluate(data):
    x, y = data[..., :-2], data[..., -2:]
    results = {}
    for k, picks in indices(x, y).items():
        selected = data[np.arange(len(data)), picks]
        tp, total = selected[:, -2:].sum(axis=0).tolist()
        n = float(selected[:, 4].sum())
        results[k] = dict(f1=2 * tp / (total + n), tp=tp, total=total, n=n)
    return results


def main():
    torch.set_num_threads(1)
    path = OUT / 'rooms.npz'
    data = np.load(path, allow_pickle=False)
    history = {s: train(data['train'], s) for s in T['seeds']}
    result = dict(sha256=digest(path), history=history, config=T)
    for k in ('val', 'shift'):
        result[k] = evaluate(data[k])
        print(k, {name: round(v['f1'], 4) for name, v in result[k].items()})
    (OUT / 'learn.json').write_text(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

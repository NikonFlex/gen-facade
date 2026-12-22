"""Listwise ranking of finish candidates for a single house and request."""

import torch
from torch import nn

HIDDEN = 32
EPOCHS = 160
LEARNING_RATE = 0.015


def network(width):
    return nn.Sequential(
        nn.Linear(width, HIDDEN),
        nn.SiLU(),
        nn.Linear(HIDDEN, HIDDEN),
        nn.SiLU(),
        nn.Linear(HIDDEN, 1, bias=False),
    )


def _matrix(features):
    x = torch.tensor(features, dtype=torch.float32)
    if x.ndim != 2 or not x.numel() or not torch.isfinite(x).all():
        raise ValueError("Expected a non-empty matrix of finite values")
    return x


def _batch(groups):
    if not groups:
        raise ValueError("Missing training requests")
    features, targets = [], []
    for rows, winners in groups:
        x = _matrix(rows)
        if features and x.size(1) != features[0].size(1):
            raise ValueError("Inconsistent feature widths across requests")
        if not winners or any(type(i) is not int or not 0 <= i < len(x) for i in winners):
            raise ValueError("Each request needs valid winner indices")
        if len(set(winners)) != len(winners):
            raise ValueError("Duplicate winner")
        y = torch.zeros(len(x))
        y[winners] = 1 / len(winners)
        features.append(x)
        targets.append(y)
    batch = nn.utils.rnn.pad_sequence(features, batch_first=True)
    target = nn.utils.rnn.pad_sequence(targets, batch_first=True)
    valid = torch.arange(batch.size(1)) < torch.tensor([len(x) for x in features])[:, None]
    return batch, target, valid


def _loss(scores, targets, valid):
    # Zero probability times negative infinity would make soft-label cross entropy NaN.
    masked = scores.masked_fill(~valid, torch.finfo(scores.dtype).min)
    return nn.CrossEntropyLoss()(masked, targets)


def fit(groups, seed=782):
    """Fit on pairs of candidate matrices and lists of equally good row indices."""
    features, targets, valid = _batch(groups)
    with torch.random.fork_rng(devices=[]):
        torch.default_generator.manual_seed(seed)
        net = network(features.size(-1))
    optimizer = torch.optim.AdamW(net.parameters(), lr=LEARNING_RATE)
    for _ in range(EPOCHS):
        optimizer.zero_grad()
        loss = _loss(net(features).squeeze(-1), targets, valid)
        if not torch.isfinite(loss):
            raise FloatingPointError("Non-finite training loss")
        loss.backward()
        optimizer.step()
    return net.eval()


@torch.inference_mode()
def predict(net, features) -> list[int]:
    """Return candidate indices, highest score first, retaining input order on ties."""
    x = _matrix(features)
    if x.size(1) != net[0].in_features:
        raise ValueError("Feature width does not match checkpoint")
    scores = net(x).squeeze(-1)
    if not torch.isfinite(scores).all():
        raise FloatingPointError("Non-finite candidate score")
    return scores.argsort(descending=True, stable=True).tolist()

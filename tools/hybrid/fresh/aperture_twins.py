"""Нижняя граница F6 и диагностические ошибки модели F14 при одном запросе."""
import json
from pathlib import Path
from statistics import mean

import numpy
import torch

from tools.hybrid.fresh.aperture_scores import export, models, score
from tools.hybrid.fresh.aperture_transfer import cases, predictions
from tools.hybrid.fresh.apertures import ROOT
from tools.hybrid.fresh.completion import excluded
from tools.hybrid.fresh.identify import bound
from tools.hybrid.fresh.twins import DIR

REPORT = Path('docs/hybrid/aperture-twins.tsv')


def verify(truth,errors):
    for i, achieved in enumerate(errors.max(axis=0)):
        lower = 1000*bound(truth,[i])
        if achieved+1.e-3 < lower:
            raise ValueError('Нарушена нижняя граница')
    return float(errors.max(axis=0).min())


def audit(nets,index):
    rows = json.loads((DIR/f'plan-{index:02}.json').read_text())
    answers = json.loads((DIR/f'answers-{index:02}.json').read_text())
    full = numpy.asarray(list(answers.values()))
    scores = {}
    seen = {}
    for name,y in answers.items():
        (x,_,valid),hint = cases(rows,y)
        target = torch.tensor(y).expand(len(y),-1,-1)
        mask = excluded(valid,hint)
        for key,pred in predictions(nets,rows,y).items():
            for i,heights in enumerate(y):
                stamp = (key,i,*heights)
                if stamp in seen and not torch.equal(seen[stamp],pred[i]):
                    raise ValueError('Разные ответы на неразличимых входах')
                seen[stamp] = pred[i]
            mae = (pred-target).abs().mean(dim=-1).double()
            errors = (mae*mask).sum(dim=1)*1000/mask.sum(dim=1)
            result = score((x,target,valid),hint,pred)
            scores.setdefault(key,{})[name] = dict(result,by_hint=errors.tolist())
    (ROOT/f'twins-{index:02}.json').write_text(json.dumps(scores,allow_nan=False))
    for key,items in scores.items():
        parts = list(items.values())
        worst = verify(full,numpy.array([a['by_hint'] for a in parts]))
        yield dict(plan=index,method=key,minimax=worst,mae=mean(a['mae'] for a in parts),
                   f75=mean(a['f75'] for a in parts),refused=sum(a['refused'] for a in parts))


if __name__ == '__main__':
    nets,_=models()
    export([r for i in range(24) for r in audit(nets,i)],REPORT)

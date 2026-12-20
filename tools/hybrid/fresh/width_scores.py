"""F14c. Парные проверки чувствительности к ширине при неизменной геометрии."""
import json
from pathlib import Path

import torch

from tools.hybrid.fresh import twins, width_train
from tools.hybrid.fresh.aperture_limits import record, synthetic, transfer, variants
from tools.hybrid.fresh.aperture_scores import export, models, score
from tools.hybrid.fresh.aperture_transfer import cases
from tools.hybrid.fresh.apertures import ROOT, sha
from tools.hybrid.fresh.completion import PARAMS, Network
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.width_train import DIR, METHODS

REPORT = Path('docs/hybrid/width-effects.tsv')


class Masked(torch.nn.Module):
    def __init__(self,model):
        super().__init__()
        self.model=model

    def forward(self,data,valid):
        features=data.clone()
        # Ширина, ширина подсказки, модуль разности. Остальные признаки не меняются.
        features[:,:,[4,7,12]]=0
        return self.model(features,valid)


def controls():
    original,manifest=models()
    nets={k:v for k,v in original.items() if k.startswith('set_')}
    nets.update({'inference_'+k.split('_')[1]:Masked(v) for k,v in list(nets.items())})
    info=json.loads((DIR/'fit.json').read_text())
    if info['base']!=sha(ROOT/'fit.json') or info['code']!=sha(Path(width_train.__file__)):
        raise ValueError('Другая обучающая выборка или преобразование')
    for kind in METHODS:
        runs=info['results'][kind]['runs']
        if [t['seed'] for t in runs]!=PARAMS['seeds']:
            raise ValueError('Изменились инициализации')
        for trial in runs:
            path=DIR/kind/trial['file']
            if sha(path)!=trial['sha256'] or trial['model']!='set':
                raise ValueError('Подмена модели')
            net=Network('set')
            net.load_state_dict(torch.load(path,weights_only=True,map_location='cpu'))
            nets[f"{kind}_{trial['seed']}"]=Masked(net.eval()) if kind=='masked' else net.eval()
    return nets,manifest


def counterexamples(nets,index):
    rows=json.loads((twins.DIR/f'plan-{index:02}.json').read_text())
    answers=json.loads((twins.DIR/f'answers-{index:02}.json').read_text())
    (x,_,valid),hint=cases(rows,next(iter(answers.values())))
    k=len(answers)
    truth=torch.tensor(list(answers.values())).repeat_interleave(len(x),dim=0)
    batch=x.repeat(k,1,1),truth,valid.repeat(k,1)
    query=hint.repeat(k)
    for name,pred,change in variants(nets,batch,query,batch[0][:,:,2]):
        yield record(f'twins-{index:02}',name,score(batch,query,pred),change)


def main():
    nets,manifest=controls()
    results=[r for s in ['validation','shift'] for r in synthetic(nets,manifest,s)]
    for path in inputs():
        results.extend(transfer(nets,path))
        print(path.name,flush=True)
    for index in range(24):
        results.extend(counterexamples(nets,index))
    export(results,REPORT)


if __name__ == '__main__':
    main()

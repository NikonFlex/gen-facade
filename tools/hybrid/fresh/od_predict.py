"""F15. Замороженные методы F14 на сечениях с известной привязкой к уровню."""
import json
from functools import lru_cache

import numpy as np
import shapely

from tools.hybrid.fresh.aperture_limits import local
from tools.hybrid.fresh.aperture_scores import TOL_M, estimates, export
from tools.hybrid.fresh.aperture_transfer import cases
from tools.hybrid.fresh.apertures import sha
from tools.hybrid.fresh.generate import interval
from tools.hybrid.fresh.od_given import COVER, ROOT
from tools.hybrid.fresh.od_plan import BASE
from tools.hybrid.fresh.width_scores import controls

REPORT=COVER.with_name('opening-predictions.tsv')


@lru_cache(maxsize=256)
def solid(wkt):
    geom=shapely.from_wkt(wkt).buffer(1.e-5)
    shapely.prepare(geom)
    return geom


def outside(plan,checks,low,top):
    result=np.zeros_like(low,dtype=bool)
    start=0
    for row,check in zip(plan,checks,strict=True):
        end=start+len(row['windows'])
        a,b=np.array([interval(w) for w in row['windows']]).T+check['x']
        boxes=shapely.box(a,low[:,start:end]+check['z'],b,top[:,start:end]+check['z'])
        result[:,start:end]=~shapely.covers(solid(check['wall']),boxes)
        start=end
    if start!=low.shape[1]:
        raise ValueError('Неверное число проёмов')
    return result


def validate(plan,checks,pred,plane):
    low,top=pred.transpose(2,0,1)
    mask=~np.eye(len(low),dtype=bool)
    wall=mask & outside(plan,checks,low,top)
    missed=mask & ((low>=plane-TOL_M)|(top<=plane+TOL_M))
    sizes=[len(row['windows']) for row in plan]
    starts=np.cumsum([0,*sizes[:-1]])
    failed=np.zeros(len(low),dtype=bool)
    for i,check in zip(starts,checks,strict=True):
        failed[i+np.asarray(check.get('failed',[]),dtype=int)]=True
    refused=np.logical_or.reduceat(wall|missed|(mask & failed),starts,axis=1)
    keep=mask & ~np.repeat(refused,sizes,axis=1)
    stats=dict(negative=int((mask & (low < -TOL_M)).sum()),
               plane=int(missed.sum()),wall=int(wall.sum()),refused=int(refused.sum()),
               kept=int(keep.sum()),requested=int(mask.sum()))
    return mask,keep,stats


def assess(plan,answer,pred,plane):
    goal=np.asarray(answer['bounds'])
    values=np.asarray(pred,dtype=float)
    n=len(goal)
    if n<2 or values.shape!=(n,n,2) or not np.isfinite(values).all():
        raise ValueError('Нет пар для сравнения или неверный размер')
    mask,keep,stats=validate(plan,answer['checks'],values,plane)
    delta=np.abs(goal-values).mean(axis=-1)*1000
    query=(mask*delta).sum(axis=1)/(n-1)
    size=answer['total']-1
    stats.update(mae=query.mean(),worst=query.max(),
                 kept_mm=delta[keep].mean() if keep.any() else None)
    a,b=values.transpose(2,0,1)
    c,d=goal.T
    shared=np.maximum(0,np.minimum(b,d)-np.maximum(a,c))
    union=(b-a)+(d-c)-shared
    for level in (50,75):
        hit=mask & (b>a) & (shared+TOL_M>=level/100*union)
        stats[f'visible{level}']=hit.sum()/(n*(n-1))
        stats[f'full{level}']=2*hit.sum()/(n*(n-1+size))
        stats[f'retained{level}']=2*(hit & keep).sum()/(n*(n-1+size))
        stats[f'checked{level}']=(2*(hit & keep).sum(axis=1)/(keep.sum(axis=1)+size)).mean()
    return stats


def predict(nets,plan,observed,scenario):
    pitch,upper=scenario
    rows=[dict(r,pitch=pitch,level=min(r['level'],1) if upper else r['level']) for r in plan]
    batch,hint=cases(rows,observed)
    return estimates(nets,batch,hint,negative=False)|local(batch,hint)


def load(path,meta):
    a,b=path/'plan.json',path/'truth.json'
    if sha(a)!=meta['plan'] or sha(b)!=meta['answer']:
        raise ValueError('Подмена задания')
    return json.loads(a.read_text()),json.loads(b.read_text())


def evaluate(nets,project,plane,meta):
    path=ROOT/project/str(plane)
    plan,answer=load(path,meta)
    observed=answer['bounds']
    exact=[observed]*len(observed)
    reference=assess(plan,answer,exact,plane)
    if reference['refused'] or not np.isclose(
            reference['checked75'],meta['ceiling'],atol=1.e-12,rtol=0):
        raise ValueError(f'Противоречие контрольного сечения {project} {plane} {reference}')
    scenarios=[(3.,False)]
    if plane==BASE:
        scenarios.extend([(2.7,False),(3.3,False),(3.,True)])
    for pitch,upper in scenarios:
        predictions=predict(nets,plan,observed,(pitch,upper))
        for name,value in predictions.items():
            results=assess(plan,answer,value.numpy(),plane)
            yield dict(project=project,slice=plane,pitch=pitch,binary=upper,method=name,
                       visible=len(observed),total=answer['total'],ceiling=meta['ceiling'],**results)


def main():
    nets,_=controls()
    data=json.loads(COVER.read_text())
    rows=[]
    for project,report in data.items():
        for level,meta in report['parts'].items():
            if not meta['skip']:
                rows.extend(evaluate(nets,project,float(level),meta))
                print(project,level,len(rows),flush=True)
    export(rows,REPORT)


if __name__ == '__main__':
    main()

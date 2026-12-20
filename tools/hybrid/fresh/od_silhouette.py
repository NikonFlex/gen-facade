"""F15c. Только локальные пределы контура. Проверки ширины допустимой области."""
import json

import numpy as np
import shapely

from tools.hybrid.fresh.aperture_limits import MIN_HEIGHT
from tools.hybrid.fresh.aperture_scores import TOL_M, export
from tools.hybrid.fresh.generate import interval
from tools.hybrid.fresh.od_corridor import MARGIN, correct, corridor
from tools.hybrid.fresh.od_given import COVER, ROOT
from tools.hybrid.fresh.od_predict import assess, load, predict
from tools.hybrid.fresh.width_scores import controls

REPORT=COVER.with_name('opening-silhouette.tsv')
GROUPS=COVER.with_name('opening-slack.tsv')


def centre(first,last,plane):
    if last-first<MIN_HEIGHT or not first<=plane-MARGIN<plane+MARGIN<=last:
        raise ValueError('Нет допустимой пары')
    # Треугольник u>=b+h, b>=first, u<=last ограничиваем плоскостью сечения.
    triangle=shapely.Polygon([(first,first+MIN_HEIGHT),(first,last),(last-MIN_HEIGHT,last)])
    region=triangle & shapely.box(first,plane+MARGIN,plane-MARGIN,last)
    if region.area==0:
        raise ValueError('Вырожденная область допустимых пар')
    return region.centroid.x,region.centroid.y


def geometry(limits,plane):
    first,last=limits.T
    result=dict(centroid=np.array([centre(a,b,plane) for a,b in limits]))
    for key,pair in [('middle',[.25,.75]),('prop',[.30,.75])]:
        result[key]=first[:,None]+(last-first)[:,None]*pair
    return {k:np.broadcast_to(v,(len(limits),*v.shape)) for k,v in result.items()}


def groups(output,limits,answer,record):
    goal=np.array(answer['bounds'])
    n=len(goal)
    mask=~np.eye(n,dtype=bool)
    slack=np.diff(limits,axis=1).ravel()-np.diff(goal,axis=1).ravel()
    if slack.min() < -TOL_M:
        raise ValueError('Проём больше доступной высоты')
    labels=np.searchsorted([.3+TOL_M,1.+TOL_M],slack)
    b,u=output.transpose(2,0,1)
    c,d=goal.T
    common=np.maximum(0,np.minimum(u,d)-np.maximum(b,c))
    matched=common+TOL_M>=.75*(u-b+d-c-common)
    for i,name in enumerate(['small','medium','large']):
        pick=mask & (labels==i)
        if not pick.any():
            continue
        hits=int(matched[pick].sum())
        yield dict(**record,slack=name,targets=int((labels==i).sum()),pairs=int(pick.sum()),
                   mae=np.abs(output-goal)[pick].mean()*1000,rate=hits/pick.sum(),
                   retained75=2*hits/(n*(n-1+answer['total']-1)))


def evaluate(nets,project,plane,meta):
    plan,answer=load(ROOT/project/str(plane),meta)
    limits=np.array([corridor(check,interval(w),plane) for row,check in zip(
        plan,answer['checks'],strict=True) for w in row['windows']])
    predictions=predict(nets,plan,answer['bounds'],(3.,False))
    raw={k:v.numpy().astype(float) for k,v in predictions.items()}
    mask=~np.eye(len(limits),dtype=bool)
    for name,value in (raw|geometry(limits,plane)).items():
        output,failed=correct(value,limits,plane)
        results=assess(plan,answer,output,plane)
        if failed.any() or results['refused']:
            raise ValueError('Не все прогнозы имеют допустимое положение')
        record=dict(project=project,slice=plane,method=name)
        parts=list(groups(output,limits,answer,record))
        if abs(sum(r['retained75'] for r in parts)-results['retained75'])>1.e-10:
            raise ValueError('Потеря совпадений в группах')
        count=int(((output[:,:,1]>3.+TOL_M)&mask).sum())
        changed=int(((np.abs(value-output).max(axis=-1)>1.e-8)&mask).sum())
        yield dict(**record,changed=changed,above=count,**results),parts


def main():
    nets,_=controls()
    data=json.loads(COVER.read_text())
    rows,parts=[],[]
    for project,report in data.items():
        for level,meta in report['parts'].items():
            if meta['skip']:
                continue
            for record,slices in evaluate(nets,project,float(level),meta):
                rows.append(record)
                parts.extend(slices)
    export(rows,REPORT)
    export(parts,GROUPS)


if __name__ == '__main__':
    main()

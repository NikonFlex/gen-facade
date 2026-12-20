"""F15b. Дополнительный ввод контура без проёмов. Проверка по всей ширине."""
import json

import numpy as np
import shapely

from tools.hybrid.fresh.aperture_limits import MIN_HEIGHT
from tools.hybrid.fresh.aperture_scores import export
from tools.hybrid.fresh.generate import interval
from tools.hybrid.fresh.od_given import COVER, ROOT
from tools.hybrid.fresh.od_predict import assess, load, predict
from tools.hybrid.fresh.width_scores import controls

REPORT=COVER.with_name('opening-corridor.tsv')
MARGIN=.001


def corridor(check,span,plane):
    a,b=np.round(np.array(span)+check['x'],7)
    z=plane+check['z']
    wall=shapely.from_wkt(check['wall'])
    if not shapely.covers(wall,shapely.LineString([(a,z),(b,z)])):
        raise ValueError('Срез разрыва выходит за стену')
    _,bottom,_,top=wall.bounds
    outside=shapely.box(a,bottom,b,top)-wall
    for part in shapely.get_parts(outside):
        if not part.area:
            continue
        _,low,_,high=part.bounds
        if high<=z:
            bottom=max(bottom,high)
        elif low>=z:
            top=min(top,low)
        else:
            raise ValueError('Разрыв пересекает пустоту оболочки')
    return bottom-check['z'],top-check['z']


def correct(values,limits,plane):
    low,top=values.transpose(2,0,1)
    first,last=limits.T
    left,right=plane-MARGIN,plane+MARGIN
    failed=(first>left)|(last<right)|(first+MIN_HEIGHT>last)
    b=np.clip(low,first,left)
    u=np.clip(top,right,last)
    # При нарушении высоты ближайшая пара лежит на отрезке u=b+MIN_HEIGHT.
    joint=np.clip((low+top-MIN_HEIGHT)/2,
                  np.maximum(first,right-MIN_HEIGHT),np.minimum(left,last-MIN_HEIGHT))
    short=b+MIN_HEIGHT>u
    out=np.stack([np.where(short,joint,b),np.where(short,joint+MIN_HEIGHT,u)],axis=-1)
    return np.where(failed[None,:,None],values,out),failed


def domains(plan,checks,plane):
    spans=[corridor(check,interval(w),plane) for row,check in zip(plan,checks,strict=True)
           for w in row['windows']]
    base=np.tile([0.,max(3.,plane+MARGIN)],(len(spans),1))
    combined=np.array(spans)
    combined[:,0]=np.maximum(combined[:,0],base[:,0])
    combined[:,1]=np.minimum(combined[:,1],base[:,1])
    return dict(plane=base,contour=combined)


def failures(plan,checks,failed):
    start=0
    for row,check in zip(plan,checks,strict=True):
        end=start+len(row['windows'])
        yield dict(check,failed=np.flatnonzero(failed[start:end]).tolist())
        start=end


def evaluate(nets,project,plane,meta):
    plan,answer=load(ROOT/project/str(plane),meta)
    observed=answer['bounds']
    options=domains(plan,answer['checks'],plane)
    for name,value in predict(nets,plan,observed,(3.,False)).items():
        raw=value.numpy().astype(float)
        for mode,limits in options.items():
            output,failed=correct(raw,limits,plane)
            changed=np.max(np.abs(output-raw),axis=2)>1.e-8
            np.fill_diagonal(changed,False)
            checks=list(failures(plan,answer['checks'],failed))
            results=assess(plan,dict(answer,checks=checks),output,plane)
            yield dict(project=project,slice=plane,method=name,mode=mode,
                       changed=int(changed.sum()),infeasible=int(failed.sum()),**results)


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

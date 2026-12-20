"""F15b. Дополнительный ввод контура без проёмов. Проверка по всей ширине."""

import numpy
import shapely

from tools.hybrid.fresh.generate import interval
from tools.hybrid.fresh.od_given import COVER, ROOT
from tools.hybrid.fresh.od_predict import assess, evaluate_slices, load, predict
from tools.hybrid.fresh.tables import MIN_HEIGHT

REPORT=COVER.with_name('opening-corridor.tsv')
MARGIN=.001


def corridor(check,span,plane):
    a,b=numpy.round(numpy.array(span)+check['x'],7)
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
    b=numpy.clip(low,first,left)
    u=numpy.clip(top,right,last)
    # При нарушении высоты ближайшая пара лежит на отрезке u=b+MIN_HEIGHT.
    joint=numpy.clip((low+top-MIN_HEIGHT)/2,
                  numpy.maximum(first,right-MIN_HEIGHT),numpy.minimum(left,last-MIN_HEIGHT))
    short=b+MIN_HEIGHT>u
    out=numpy.stack([numpy.where(short,joint,b),numpy.where(short,joint+MIN_HEIGHT,u)],axis=-1)
    return numpy.where(failed[None,:,None],values,out),failed


def domains(plan,checks,plane):
    spans=[corridor(check,interval(w),plane) for row,check in zip(plan,checks,strict=True)
           for w in row['windows']]
    base=numpy.tile([0.,max(3.,plane+MARGIN)],(len(spans),1))
    combined=numpy.array(spans)
    combined[:,0]=numpy.maximum(combined[:,0],base[:,0])
    combined[:,1]=numpy.minimum(combined[:,1],base[:,1])
    return dict(plane=base,contour=combined)


def failures(plan,checks,failed):
    start=0
    for row,check in zip(plan,checks,strict=True):
        end=start+len(row['windows'])
        yield dict(check,failed=numpy.flatnonzero(failed[start:end]).tolist())
        start=end


def evaluate(nets,project,plane,meta):
    plan,answer=load(ROOT/project/str(plane),meta)
    observed=answer['bounds']
    options=domains(plan,answer['checks'],plane)
    for name,value in predict(nets,plan,observed,(3.,False)).items():
        raw=value.numpy().astype(float)
        for mode,limits in options.items():
            output,failed=correct(raw,limits,plane)
            changed=numpy.max(numpy.abs(output-raw),axis=2)>1.e-8
            numpy.fill_diagonal(changed,False)
            checks=list(failures(plan,answer['checks'],failed))
            results=assess(plan,dict(answer,checks=checks),output,plane)
            yield dict(project=project,slice=plane,method=name,mode=mode,
                       changed=int(changed.sum()),infeasible=int(failed.sum()),**results)


def main():
    evaluate_slices(evaluate, REPORT)


if __name__ == '__main__':
    main()

"""F15c. Что даёт адресная привязка высот к собственной стене."""
import json

import numpy as np

from tools.hybrid.fresh.aperture_scores import TOL_M, export
from tools.hybrid.fresh.generate import interval
from tools.hybrid.fresh.od_corridor import correct, corridor, domains
from tools.hybrid.fresh.od_given import COVER, ROOT
from tools.hybrid.fresh.od_predict import assess, load
from tools.hybrid.fresh.od_silhouette import geometry

REPORT=COVER.with_name('opening-exchange.tsv')


def exchange(values,limits,goal,plane):
    # Строка i предлагает остальным окнам пару отметок геометрической базы окна i.
    n=len(values)
    raw=np.broadcast_to(values[:,None,:],(n,n,2))
    predictions,failed=correct(raw,limits,plane)
    if failed.any():
        raise ValueError('Недостижимая ось')
    mask=~np.eye(n,dtype=bool)
    error=np.abs(predictions-goal).mean(axis=-1)*1000
    b,u=predictions.transpose(2,0,1)
    c,d=goal.T
    shared=np.maximum(0,np.minimum(u,d)-np.maximum(b,c))
    matched=shared+TOL_M>=.75*(u-b+d-c-shared)
    return dict(pairs=n*(n-1),mae=error[mask].mean(),rate=matched[mask].mean())


def evaluate(project,plane,meta):
    plan,answer=load(ROOT/project/str(plane),meta)
    checks=answer['checks']
    pure=np.array([corridor(check,interval(w),plane) for row,check in zip(
        plan,checks,strict=True) for w in row['windows']])
    goal=np.array(answer['bounds'])
    for mode,limits in [('pure',pure),('bounded',domains(plan,checks,plane)['contour'])]:
        for name,value in geometry(limits,plane).items():
            output,failed=correct(value,limits,plane)
            metrics=assess(plan,answer,output,plane)
            if failed.any() or metrics['refused']:
                raise ValueError('Геометрическая база нарушает условия')
            other=exchange(output[0],limits,goal,plane)
            yield dict(project=project,slice=plane,mode=mode,method=name,
                       axes=len(goal),below=metrics['negative']//(len(goal)-1),mae=metrics['mae'],
                       rate=metrics['visible75'],retained75=metrics['retained75'],
                       other_mm=other['mae'],other_rate=other['rate'],
                       other_retained75=other['rate']*meta['ceiling'])


def main():
    rows=[]
    for project,report in json.loads(COVER.read_text()).items():
        for level,meta in report['parts'].items():
            if not meta['skip']:
                rows.extend(evaluate(project,float(level),meta))
    export(rows,REPORT)


if __name__ == '__main__':
    main()

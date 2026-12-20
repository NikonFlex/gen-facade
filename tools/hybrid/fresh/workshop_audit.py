"""F17. Сверяем JS против независимых реализаций F3, F4c и F14b."""
import hashlib
import json
from collections import Counter
from functools import cache
from pathlib import Path

import torch

from tools.hybrid.fresh.aperture_limits import project
from tools.hybrid.fresh.generate import (
    DATA,
    clearance,
    interval,
    layout,
    runs,
    vertical,
    violations,
)
from tools.hybrid.fresh.trim import extent, profiles
from tools.hybrid.fresh.workshop_inputs import SOURCES, VIEW

REPORT=Path('docs/hybrid/workshop.json')
INPUT=VIEW/'workshop'


def check(ok,why):
    if not ok:
        raise ValueError(why)


def proposals(r,opt):
    if opt['mode']=='given':
        return r['windows']
    raw=layout(runs(r),opt['step'],opt['width'])
    return [w for w in raw if not violations(r,vertical(w,r['pitch'],opt['rule']))]


@cache
def projection(low,high,limit):
    dims=torch.tensor([low,high],dtype=torch.float64)
    return project(dims,torch.tensor(limit,dtype=torch.float64)).tolist()


def expected(r,gap,opt,request):
    v=vertical(gap,r['pitch'],opt['rule'])
    low,high=v['sill'],v['sill']+v['height']
    if request:
        low,high=request['low'],request['high']
    cap=clearance(r,gap)
    a,b=projection(low,high,cap)
    return dict(gap,sill=a,height=b-a),high>cap+1.e-8


def compare(r,w,box):
    check(box['offset']==w['offset'] and box['width']==w['width'],'Сдвинута ось или ширина')
    check(not violations(r,box),'Нарушение стены')
    check(abs(box['sill']-w['low'])<1.e-8,'Не совпал подоконник')
    check(abs(box['sill']+box['height']-w['high'])<1.e-8,'Не совпал верх')
    full=extent(box,w['trim'])
    check(not violations(r,full),'Оформление вышло за границу')
    return interval(full)


def verify_row(r,windows,opt,request):
    gaps=proposals(r,opt)
    check(len(gaps)==len(windows),'Потерян проём')
    boxes=[]
    end=0.
    for gap,w in zip(gaps,windows,strict=True):
        target=request if request and w['id'] in request['ids'] else None
        box,adjusted=expected(r,gap,opt,target)
        check(adjusted==w['adjusted'],'Скрытая коррекция')
        a,b=compare(r,w,box)
        check(a>=end-1.e-8,'Столкновение деталей')
        end=b
        boxes.append(box)
    kinds={'wide':('wide','flat'),'flat':('flat',),'bare':()}[opt['trim']]
    best=profiles(r,boxes,True,kinds) if kinds else dict(wide=0,flat=0,bare=len(boxes))
    counts=Counter(w['trim'] for w in windows)
    check(all(counts[k]==best[k] for k in ('wide','flat','bare')),'Не совпал оптимум оформления')
    return counts['wide'],counts['flat'],counts['bare']


def targets(rows,opt,request):
    groups={}
    for row in rows:
        prefix=row['side']+str(row['level']+1)+'.'
        for i,gap in enumerate(proposals(row,opt)):
            groups[prefix+str(i+1)]=clearance(row,gap)
    key=request['id']
    check(key in groups,'Неизвестный образец')
    by={'one':slice(None),'row':slice(2),'floor':slice(1,2),'house':slice(0)}
    s=by[request['scope']]
    ids=[k for k in groups if k[s]==key[s]]
    rejected=[] if request['fit'] else [k for k in ids if request['high']>groups[k]+1.e-8]
    return ids,rejected


def verify_case(rows,record):
    opt=dict(record['opt'],trim=record['trim'])
    request=record['request']
    ids,fail=targets(rows,opt,request) if request else ([],[])
    check(fail==[w['id'] for w in record['refused']],'Отказ вне ожидаемой группы')
    applied=dict(request,ids=ids) if request and not fail else None
    acc=Counter(runs=1,refused=int(bool(fail)))
    for row,result in zip(rows,record['rows'],strict=True):
        check(all(row[k]==result[k] for k in row if k not in ('windows','doors')),'Подмена стены')
        doors=[dict(d,low=0,high=2.1) for d in row['doors']]
        check(doors==result['doors'],'Двери не сохранены')
        windows=result['windows']
        for i,w in enumerate(windows):
            check(w['id']==f"{row['side']}{row['level']+1}.{i+1}",'Неверный номер')
        a,b,c=verify_row(row,windows,opt,applied)
        acc.update(wide=a,flat=b,bare=c,windows=len(windows),
                   adjusted=sum(w['adjusted'] for w in windows))
    return acc


def main():
    stats={key:{mode:Counter() for mode in ('given','blind')} for key in SOURCES}
    tests=DATA.parent/'workshop.jsonl'
    seen=set()
    for line in tests.read_text().splitlines():
        trial=json.loads(line)
        key=trial['key']
        mode=trial['opt']['mode']
        stamp=json.dumps({k:trial[k] for k in ('key','opt','request','trim')},sort_keys=True)
        check(stamp not in seen,'Повтор условия')
        seen.add(stamp)
        path=(DATA.parent/'lev/cases' if key.startswith('lev') else DATA)/key/f'{mode}.json'
        actual=(INPUT/f'{key}-{mode}.json').read_bytes()
        check(path.read_bytes()==actual,'Подмена исходного плана')
        stats[key][mode].update(verify_case(json.loads(path.read_text()),trial))
    for group in stats.values():
        for mode,size in [('given',78),('blind',624)]:
            check(group[mode]['runs']==size,'Число проверок')
    digest=hashlib.sha256(tests.read_bytes()).hexdigest()
    report=dict(sha256=digest,inputs=json.loads((INPUT/'projects.json').read_text()),stats=stats)
    REPORT.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    print(len(seen),sum((v for group in stats.values() for v in group.values()),Counter()))


if __name__=='__main__':
    main()

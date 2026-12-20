"""F15. Виртуальный план на назначенном уровне с готовыми классами проёмов."""
import json
from collections import defaultdict

import shapely

from tools.hybrid.fresh.apertures import sha
from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects
from tools.hybrid.fresh.od_plan import HEIGHTS_M, hits, limits

ROOT=DIR/'given'
COVER=REGISTER.with_name('opening-given.json')


def coords(items,start):
    windows=[]
    bounds=[]
    end=start
    for o in sorted(items,key=lambda o:o['box'][0]):
        a,b,c,d=o['box']
        if a<end-1.e-6:
            raise ValueError('Оси одного среза перекрываются')
        end=c
        windows.append(dict(offset=round((a+c)/2-start,7),width=round(c-a,7)))
        bounds.append([round(b-o['level_z'],7),round(d-o['level_z'],7)])
    return windows,bounds


def prepare(rows,walls,plane):
    groups=defaultdict(list)
    for i in hits(limits(rows,'level_z'),plane):
        o=rows[i]
        groups[(o['level_z'],o['host'])].append(o)
    levels=sorted({z for z,_ in groups})
    answer=dict(bounds=[],checks=[],total=len(rows))
    plan=[]
    for (z,host),items in sorted(groups.items()):
        wall=walls[str(host)][1]['full_wkt']
        start,_,end,_=shapely.from_wkt(wall).bounds
        origins={o['origin'] for o in items}
        if len(origins)!=1:
            raise ValueError('Разные начала координат у одной стены')
        windows,bounds=coords(items,start)
        plan.append(dict(length=round(end-start,7),level=levels.index(z),windows=windows))
        answer['bounds'].extend(bounds)
        answer['checks'].append(dict(wall=wall,x=start,z=z-origins.pop()))
    return plan,answer


def write(data,path):
    path.write_text(json.dumps(data,allow_nan=False,sort_keys=True,indent=2)+'\n')
    return sha(path)


def section(rows,walls,plane,path):
    plan,answer=prepare(rows,walls,plane)
    path.mkdir(exist_ok=True,parents=True)
    visible=len(answer['bounds'])
    left=visible-1
    ceiling=2*left/(left+len(rows)-1) if left>0 else None
    return dict(rows=len(plan),visible=visible,total=len(rows),ceiling=ceiling,
                plan=write(plan,path/'plan.json'),answer=write(answer,path/'truth.json'),
                skip='fewer_than_two' if left<=0 else None)


def run(record):
    base=DIR/record['id']
    sources=[base.with_suffix(f'.{s}.json') for s in ('levels','voids')]
    levels,voids=[json.loads(path.read_text()) for path in sources]
    if not levels['source']==voids['source']==record['sha256']:
        raise ValueError('Изменился исходный IFC')
    rows=levels['rows']
    for o in rows:
        shape=shapely.from_wkt(o['shape'])
        if shape.area/shape.envelope.area<.99999 or o['level_z'] is None:
            raise ValueError('Не прямоугольник или нет назначения уровня')
    parts={h:section(rows,voids['walls'],h,ROOT/record['id']/str(h)) for h in HEIGHTS_M}
    return dict(source=record['sha256'],inputs=list(map(sha,sources)),parts=parts)


if __name__ == '__main__':
    data={r['id']:run(r) for r in projects()}
    write(data,COVER)
    for name,r in data.items():
        print(name,{h:g['visible'] for h,g in r['parts'].items()})

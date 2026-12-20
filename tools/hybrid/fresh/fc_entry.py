"""F16b. Разные контуры проёмов в доме ИЖС-2022.0003. Привязка только для этих листов."""
import json

import numpy
import shapely

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.fc_plans import REGISTRY, ROOT, SCALE, files
from tools.hybrid.fresh.fc_section import filled, profiles

REPORT=REGISTRY.with_name('freecad-entry.json')
LAYOUT=dict(N=(150,575,302.),W=(620,1070,302.),S=(150,575,586.),E=(620,1070,586.))
COUNTS=dict(N=3,S=3,E=1,W=2)


def frame_pairs(edges,count):
    ordered=sorted(set(edges))
    if len(ordered)!=2*count:
        raise ValueError(f'Число границ {len(ordered)}, ожидалось {2*count}')
    return list(zip(ordered[::2],ordered[1::2],strict=True))


def relative(left,right,centre):
    if left<centre<right:
        raise ValueError('Вставка пересекает центр')
    return dict(side='left' if right<centre else 'right',width_mm=round((right-left)*1000,2))


def sidelight(parts):
    border,=[p for p in parts if len(p.interiors)]
    target,=[p for p in parts if border.envelope.contains(p)
             and not p.interiors and p.bounds[2]-p.bounds[0]<.5 and p.bounds[3]-p.bounds[1]>1.]
    return relative(target.bounds[0],target.bounds[2],border.envelope.centroid.x)


def lines(page):
    for path in page.get_drawings():
        for item in path['items']:
            if item[0]!=vocab.PDF_LINE:
                continue
            p,q=item[1:]
            if abs(p.x-q.x)<.001 and abs(p.y-q.y)>40:
                yield p.x,*sorted([p.y,q.y])


def front(page):
    segments=list(lines(page))
    widths,heights=[],[]
    for side,(a,b,head) in LAYOUT.items():
        edges=[(x,z,t) for x,z,t in segments if a<x<b and abs(z-head)<1]
        top=min(z for x,z,t in edges)
        frames=[(x,t) for x,z,t in edges if z-top<.02]
        pairs=frame_pairs([x for x,t in frames],COUNTS[side])
        widths.extend([(right-left)*SCALE*2 for left,right in pairs])
        heights.extend([(t-top)*SCALE*2 for x,t in set(frames) if t-top<50])
        if side=='N':
            lo,hi=pairs[1]
    if len(heights)!=14:
        raise ValueError('Нужно две вертикали у каждого окна')
    left,right=frame_pairs([x for x,z,t in segments if lo<x<hi and 317.3<z<317.7],1)[0]
    detail=relative(left*SCALE*2,right*SCALE*2,(lo+hi)*SCALE)
    return dict(insert=detail,widths=widths,heights=heights)


def plan_insert(page):
    def eligible(path):
        return tuple(round(x*255) for x in path['fill'] or [])==(99,99,99)

    pieces={tuple(p['rect']) for p in page.get_drawings() if eligible(p)
            and 499<p['rect'].x0<584 and 680<p['rect'].y0<689 and p['rect'].height<1}
    narrow,wide=sorted(pieces,key=lambda p:p[2]-p[0])
    if not (narrow[2]<wide[0] or wide[2]<narrow[0]):
        raise ValueError('Неоднозначная граница')
    return relative(narrow[0]*SCALE,narrow[2]*SCALE,(wide[0]+wide[2])*SCALE/2)


def frames(mesh,wall):
    x,y,a,b=wall.bounds
    u,v,z=mesh.transpose(2,0,1)
    for side,h,depth in [('N',u-x,v-y),('W',v-y,a-u),('S',a-u,b-v),('E',b-v,u-x)]:
        ids=(depth.min(axis=1)>-.1)&(depth.max(axis=1)<.38)
        faces=shapely.polygons(numpy.stack([h[ids],z[ids]],axis=-1))
        projection=shapely.union_all(faces[shapely.area(faces)>1.e-10],grid_size=.00001)
        yield side,sorted(shapely.get_parts(projection),key=lambda p:p.bounds[0])


def extract(tag):
    with numpy.load(ROOT/f'{tag}.bodies.npz') as data:
        bodies,items=data['triangles'],data['items']
    wall=filled(bodies,1.35,items)
    with numpy.load(ROOT/f'{tag}.npz') as data:
        parts=dict(frames(data['bottom'],wall))
    widths,heights,tops=[],[],[]
    for side,(_,solid,line) in profiles(bodies,items,wall,.19):
        border=[p for p in parts[side] if len(p.interiors)]
        if len(border)!=COUNTS[side]:
            raise ValueError('Количество наружных рам')
        for p in border:
            a,b,c,d=p.bounds
            void=shapely.box(a,-.1,c,2.7)-solid
            opening,=[s for s in shapely.get_parts(void) if s.intersects(line)]
            if abs(opening.area-opening.envelope.area)>1.e-6:
                raise ValueError('Ступенчатый проём')
            widths.append(c-a)
            tops.append(opening.bounds[3]-d)
            if b>0:
                heights.extend([d-b]*2)
    door,=[p for p in parts['N'] if len(p.interiors) and p.bounds[1]<0]
    lo,hi=door.bounds[::2]
    north=[p for p in parts['N'] if lo<=p.bounds[0] and p.bounds[2]<=hi]
    return dict(insert=sidelight(north),widths=widths,heights=heights,tops=tops)


def differences(a,b):
    mm=[1000*(x-y) for x,y in zip(a,b,strict=True)]
    return [round(min(mm),2),round(max(mm),2)]


def check(plan,face,model):
    gaps=[b-a for side in LAYOUT for a,b in plan['gaps'][side]]
    return dict(same_side=face['insert']['side']==model['insert']['side'],
                block_plan_mm=differences(model['widths'],gaps),
                block_visible_mm=differences(model['widths'],face['widths']),
                height_visible_mm=differences(model['heights'],face['heights']),
                head_space_mm=differences(model['tops'],[0]*len(gaps)))


def main():
    import pymupdf

    plans=json.loads((ROOT/'plans.json').read_text())
    faces={}
    for path in files('.pdf'):
        if path.stem in ('house1','house6'):
            with pymupdf.open(path) as pdf:
                faces[path.stem]=dict(front(pdf[1]),plan=plan_insert(pdf[3]))
    models={name:extract(name) for name in ('house3','house7')}
    pairs={k:{i:check(plans[k],v,m) for i,m in models.items()} for k,v in faces.items()}
    report=dict(pairs=pairs,plan={k:v['plan'] for k,v in faces.items()},
                inserts={k:v['insert'] for k,v in (faces|models).items()})
    REPORT.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(report)


if __name__ == '__main__':
    main()

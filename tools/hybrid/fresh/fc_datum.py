"""F16c. Контроль по раздельным телам облицовки и двум линиям цоколя."""
import json

import numpy
import shapely

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.fc_entry import COUNTS, LAYOUT, frame_pairs, frames, lines
from tools.hybrid.fresh.fc_plans import REGISTRY, ROOT, SCALE, files
from tools.hybrid.fresh.fc_section import filled

REPORT=REGISTRY.with_name('freecad-datum.json')


def vertical(edges,pair,base):
    if len(base)!=2 or not (0<base[1]-base[0]<.3):
        raise ValueError('Ожидались две границы у цоколя')
    left,right=sorted(set((a,b,x) for x,a,b in edges if x in pair))
    if left[:2]!=right[:2] or left[2]==right[2]:
        raise ValueError('Несогласованные боковые границы')
    return tuple((base[0]-z)*2*SCALE for z in left[1::-1])


def elevation(page):
    marks=list(lines(page))
    horizontal=[(p.x,p.y) for path in page.get_drawings() for op,*part in path['items']
                if op==vocab.PDF_LINE for p,q in [part] if abs(p.y-q.y)<.01 and abs(p.x-q.x)>100]
    out={}
    for side,(a,b,head) in LAYOUT.items():
        base=sorted({y for x,y in horizontal if a<x<b and 63<y-head<67})[:2]
        edges=[(x,z,t) for x,z,t in marks if a<x<b and abs(z-head)<1]
        top=min(z for x,z,t in edges)
        borders=[e for e in edges if e[1]-top<.02]
        pairs=frame_pairs([x for x,z,t in borders],COUNTS[side])
        for i,pair in enumerate(pairs):
            low,high=vertical(borders,pair,base)
            if low>0:
                out[f'{side}{i+1}']=(low,high,(base[1]-base[0])*2*SCALE)
    if len(out)!=7:
        raise ValueError('Не найдены все семь окон')
    return out


def opening(block,head,clad):
    a,b,c,d=block.bounds
    clip=shapely.box(a,-1,c,4)
    header=head&clip
    lower=clad&shapely.LineString([((a+c)/2,0),((a+c)/2,(b+d)/2)])
    if header.is_empty or lower.is_empty:
        raise ValueError('Нет видимой границы')
    # Боковые четверти не входят в центральные 3/4 ширины блока.
    inset=(c-a)/8
    interior=clad&shapely.box(a+inset,0,c-inset,(b+d)/2)
    sill=lower.bounds[3]
    edge=shapely.LineString([(a+inset,sill),(c-inset,sill)])
    if interior.bounds[3]!=sill or not interior.covers(edge):
        raise ValueError('Внизу окна есть ступень или разрыв')
    bottom=header.bounds[1]
    across=shapely.LineString([(a,bottom+.001),(c,bottom+.001)])
    return lower.bounds[3],bottom,(across&header).length/(c-a)


def facade(tris,wall,side):
    x,y,a,b=wall.bounds
    k=int(side in 'WE')
    origin=(x,y,a,b)['NWSE'.index(side)]
    plane=(y,a,b,x)['NWSE'.index(side)]
    active=abs(tris[:,:,1-k]-plane).max(axis=1)<.3
    local=(tris[active,:,k]-origin)*(-1 if side in 'SE' else 1)
    parts=shapely.polygons(numpy.stack([local,tris[active,:,2]],axis=-1))
    return shapely.union_all(parts[shapely.area(parts)>1.e-10],grid_size=.00001)


def components(tag):
    with numpy.load(ROOT/f'{tag}.bodies.npz') as data:
        wall=filled(data['triangles'],1.35,data['items'])
    out={}
    with numpy.load(ROOT/f'{tag}.npz') as data:
        base=data['floor'][:,:,2].max()
        clad=data['clad'][:,:,2].min()
        skirt=data['skirt'][:,:,2].max()
        for side,parts in frames(data['bottom'],wall):
            header=facade(data['header'],wall,side)
            cover=facade(data['clad'],wall,side)
            for i,block in enumerate(p for p in parts if len(p.interiors)):
                a,b,c,d=block.bounds
                if b<=base:
                    continue
                sill,head,coverage=opening(block,header,cover)
                out[f'{side}{i+1}']=(b-base,d-base,sill-base,head-base,coverage)
    return dict(zero=base,clad=clad-base,skirt=skirt-base,windows=out)


def record(model,key,drawn):
    low,high,gap=drawn
    b,d,sill,head,fraction=model['windows'][key]
    first=model['clad']
    second=model['skirt']+gap
    def mm(v):
        return round(v*1000,3)
    return dict(block_mm=[mm(b),mm(d)],visible_mm=[mm(sill),mm(head)],
                header_fraction=round(fraction,4),pdf_clad_delta_mm=[mm(first+low-sill),mm(first+high-head)],
                pdf_skirt_delta_mm=[mm(second+low-sill),mm(second+high-head)],pdf_joint_mm=mm(gap))


def main():
    import pymupdf

    reports={}
    for path in files('.pdf'):
        tag={'house1':'house3','house6':'house7'}.get(path.stem)
        if not tag:
            continue
        model=components(tag)
        with pymupdf.open(path) as doc:
            drawn=elevation(doc[1])
        if set(model['windows'])!=set(drawn):
            raise ValueError('Нарушена привязка порядковых номеров')
        results={key:record(model,key,coords) for key,coords in drawn.items()}
        reports[path.stem]=dict(ifc=tag,z_floor=model['zero'],z_skirt=model['skirt'],
                                z_clad=model['clad'],windows=results)
        print(path.stem,results)
    REPORT.write_text(json.dumps(reports,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    main()

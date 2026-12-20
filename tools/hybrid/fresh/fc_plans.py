"""F16. Четыре эскизных плана rmavrichev. Привязка по несущему слою, север внизу."""
import csv
import hashlib
import json
from pathlib import Path

import shapely
from shapely import affinity

from tools.hybrid.fresh import vocab

ROOT=Path('tmp/hybrid/fresh/osarch')
REGISTRY=Path('docs/hybrid/freecad-files.tsv')
SCALE=.05*25.4/72
COLOR=(220,148,35)


def files(suffix):
    with REGISTRY.open() as stream:
        for record in csv.DictReader(stream,delimiter='\t'):
            path=ROOT/record['local']
            if path.suffix!=suffix:
                continue
            data=path.read_bytes()
            blob=hashlib.sha1(f'blob {len(data)}\0'.encode()+data,usedforsecurity=False).hexdigest()
            if hashlib.sha256(data).hexdigest()!=record['sha256'] or blob!=record['git_blob']:
                raise ValueError(f'Подмена {path.name}')
            yield path


def bearing(drawings):
    contours={}
    for draw in drawings:
        if tuple(round(v*255) for v in draw['fill'] or [])!=COLOR:
            continue
        lines=draw['items']
        if not lines or any(k[0]!=vocab.PDF_LINE for k in lines):
            raise ValueError('Ожидался контур из отрезков')
        coords=tuple((a.x,a.y) if hasattr(a,'x') else tuple(a) for _,a,b in lines)
        if any(tuple(b)!=pt for (_,a,b),pt in zip(lines,coords[1:]+coords[:1],strict=True)):
            raise ValueError('Разрыв заливки')
        contours[coords]=shapely.Polygon(coords)
    if not contours or not all(p.is_valid for p in contours.values()):
        raise ValueError('Нет корректной заливки несущих стен')
    union=shapely.union_all(list(contours.values()))
    x,_,_,y=union.bounds
    result=affinity.scale(affinity.translate(union,-x,-y),SCALE,-SCALE,origin=(0,0))
    return result,len(contours)


def spaces(wall,points):
    line=shapely.LineString(points)
    result=[]
    for gap in shapely.get_parts(line-wall):
        if gap.length<.0005:
            continue
        a,b=sorted(line.project(shapely.Point(gap.coords[i])) for i in [0,-1])
        if min(a,line.length-b)<.0005:
            raise ValueError('Нарушена привязка угла')
        result.append([round(a,6),round(b,6)])
    return sorted(result)


def gaps(wall,depth=.19):
    x,y,a,b=wall.bounds
    lines=dict(N=[(x,y+depth),(a,y+depth)],W=[(a-depth,y),(a-depth,b)],
               S=[(a,b-depth),(x,b-depth)],E=[(x+depth,b),(x+depth,y)])
    return {k:spaces(wall,v) for k,v in lines.items()}


def describe(wall):
    x,y,a,b=wall.bounds
    data={h:gaps(wall,h) for h in [.095,.19,.285]}
    return dict(extent=[round(a-x,6),round(b-y,6)],area_m2=round(wall.area,6),
                stable=len({str(v) for v in data.values()})==1,gaps=data[.19],layers=data)


def plan(path):
    import pymupdf

    with pymupdf.open(path) as doc:
        views=doc[1]
        solid,unique=bearing(doc[3].get_drawings())
        return dict(**describe(solid),unique=unique,pages=len(doc),lines=len(views.get_drawings()),
                    images=len(views.get_images()),wall=solid.wkt)


if __name__ == '__main__':
    results={p.stem:plan(p) for p in files('.pdf')}
    (ROOT/'plans.json').write_text(json.dumps(results,indent=2))
    for k,v in results.items():
        print(k,v['extent'],v['stable'],v['gaps'])

"""F16. Секущая плоскость отдельно для каждого тела кладки в исходном IFC."""
import json

import numpy
import shapely

from tools.hybrid.fresh.fc_mesh import PLAN_Z, roles
from tools.hybrid.fresh.fc_plans import REGISTRY, files, gaps
from tools.hybrid.fresh.od_rooms import section

REPORT=REGISTRY.with_name('freecad-sections.json')


def filled(triangles,z,items):
    ids=numpy.asarray(items)
    if ids.shape!=(len(triangles),):
        raise ValueError('Нужно однозначное соответствие граней и тел')
    bodies=[section(triangles[ids==key],z) for key in numpy.unique(ids)]
    return shapely.union_all(bodies,grid_size=.00001)


def components(path):
    import ifcopenshell
    import ifcopenshell.geom

    # Модель должна оставаться живой до окончания обращения к C++-объектам.
    model=ifcopenshell.open(str(path))
    wall=roles(model)['wall']
    settings=ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS,True)
    shape=ifcopenshell.geom.create_shape(settings,wall)
    geom=shape.geometry
    vertices=numpy.array(geom.verts).reshape(-1,3)
    triangles=vertices[numpy.array(geom.faces).reshape(-1,3)]
    groups=numpy.array(geom.item_ids)
    solids={obj.id() for r in wall.Representation.Representations if r.RepresentationType=='Brep'
            for obj in r.Items}
    if solids and set(groups)!=solids:
        raise ValueError('Не все тела кладки найдены')
    return triangles,groups


def profiles(triangles,items,plan,depth):
    x,y,a,b=plan.bounds
    levels=dict(N=y+depth,W=a-depth,S=b-depth,E=x+depth)
    for side,h in levels.items():
        k=int(side in 'WE')
        sign=-1 if side in 'SE' else 1
        raw=triangles[:,:,[k,2,1-k]].copy()
        raw[:,:,0]=(raw[:,:,0]-(x,y,a,b)['NWSE'.index(side)])*sign
        length=(b-y) if k else (a-x)
        line=shapely.LineString([(0,PLAN_Z),(length,PLAN_Z)])
        before=section(raw,h)
        after=filled(raw,h,items)
        yield side,(before,after,line)


def verify(plan,triangles,items,depth):
    result={}
    for side,(before,after,line) in profiles(triangles,items,plan,depth):
        expected=gaps(plan,depth)[side]
        trace=[shapely.LineString([(a,PLAN_Z),(b,PLAN_Z)]) for a,b in expected]
        nominal=shapely.union_all(trace,grid_size=.00001)
        distances=[((line-wall)^nominal).length for wall in (before,after)]
        result[side]=dict(before_mm=round(1000*distances[0],3),
                          after_mm=round(1000*distances[1],3),openings=len(trace))
    return result


def run(path):
    triangles,items=components(path)
    plan=filled(triangles,PLAN_Z,items)
    baseline=section(triangles,PLAN_Z)
    numpy.savez(path.with_suffix('.bodies.npz'),triangles=triangles,items=items)
    layers={h:verify(plan,triangles,items,h) for h in (.095,.19,.285)}
    return dict(bodies=len(set(items)),plan_delta_mm2=round((baseline^plan).area*1.e6,1),
                layers=layers)


if __name__ == '__main__':
    data={p.stem:run(p) for p in files('.ifc')}
    REPORT.write_text(json.dumps(data,allow_nan=False,indent=2)+'\n')
    for k,v in data.items():
        print(k,v['bodies'],v['plan_delta_mm2'],v['layers'][.19])

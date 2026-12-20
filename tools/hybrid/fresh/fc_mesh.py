"""F16. Сравнение редакций по всем границам разрывов, только локальные сетки."""
import json

import numpy as np
from shapely import affinity

from tools.hybrid.fresh.fc_plans import REGISTRY, ROOT, describe, files
from tools.hybrid.fresh.od_mesh import mesh
from tools.hybrid.fresh.od_rooms import section

REPORT=REGISTRY.with_name('freecad-check.json')
PLAN_Z=1.35


def compare(a,b):
    if set(a['gaps'])!=set(b['gaps']):
        raise ValueError('Не совпадают стороны')
    extent=max(abs(x-y) for x,y in zip(a['extent'],b['extent'],strict=True))
    errors={}
    for side,items in a['gaps'].items():
        other=b['gaps'][side]
        if len(items)!=len(other):
            errors[side]=None
        else:
            errors[side]=max([abs(x-y) for p,q in zip(items,other,strict=True)
                              for x,y in zip(p,q,strict=True)],default=0.)
    values=[extent,*errors.values()]
    diff=round(1000*max(values),3) if None not in values else None
    return dict(extent_mm=round(extent*1000,3),max_mm=diff,same=diff is not None and diff<=2.,
                side_mm={k:round(v*1000,3) if v is not None else None for k,v in errors.items()})


def roles(model):
    proxies=model.by_type('IfcBuildingElementProxy')
    if model.by_type('IfcWall'):
        wall,=[o for o in model.by_type('IfcWall') if o.Name=='Внешняя стена ЛСР 380мм']
        return dict(wall=wall,**{f'window{o.id()}':o for o in model.by_type('IfcWindow')})
    prefixes=dict(wall='Стены несущие',roof='Габарит кровли',top='Окна кукушек',
                  header='Перемычки облицовки',clad='Облицовка 1nf',floor='Пол первого этажа',
                  skirt='Цоколь',bottom='Окна и двери 1этаж',loft='Окна и двери (мансарда)')
    found={}
    for key,prefix in prefixes.items():
        found[key],=[o for o in proxies if o.Name.startswith(prefix)]
    return found


def collect(path):
    import ifcopenshell
    import ifcopenshell.util.unit

    model=ifcopenshell.open(str(path))
    if ifcopenshell.util.unit.calculate_unit_scale(model)!=1.:
        raise ValueError('Другая единица длины')
    requested=roles(model)
    by_id={o.id():key for key,o in requested.items()}
    parts={by_id[i]:p[t] for i,p,t in mesh(model,list(requested.values()))}
    if set(parts)!=set(requested):
        raise ValueError('Не все выбранные элементы удалось прочесть')
    np.savez(path.with_suffix('.npz'),**parts)
    wall=section(parts['wall'],PLAN_Z)
    x,y,_,_=wall.bounds
    return dict(**describe(wall),wall=affinity.translate(wall,-x,-y).wkt,
                ids={k:o.id() for k,o in requested.items()},origin=[x,y])


def main():
    plans=json.loads((ROOT/'plans.json').read_text())
    models={}
    for path in files('.ifc'):
        models[path.stem]=collect(path)
        print(path.stem,models[path.stem]['gaps'],flush=True)
    (ROOT/'ifc.json').write_text(json.dumps(models,indent=2))
    checks={k:{i:compare(p,m) for i,m in models.items()} for k,p in plans.items()}
    report=dict(z=PLAN_Z,stable={k:v['stable'] for k,v in (plans|models).items()},checks=checks)
    REPORT.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(report['stable'])


if __name__ == '__main__':
    main()

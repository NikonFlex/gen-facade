"""F25. Получить анонимные группы одного типа у полостей F10 из тех же IFC."""
import hashlib
import json

from tools.hybrid.fresh.od_mesh import DIR, model_for, projects
from tools.hybrid.fresh.od_plan import BASE, hits, limits


def style(model, fills):
    from ifcopenshell.util.element import get_type

    if len(fills) != 1:
        return None
    window = model.by_id(fills[0])
    if not window.is_a('IfcWindow'):
        raise ValueError('Ожидалось заполнение окном')
    obj = get_type(window)
    if obj is None:
        return None
    if not obj.is_a('IfcWindowStyle'):
        raise ValueError('Неожиданный тип')
    return obj.id()


def observe(model, rows, cuts):
    order = {}
    out = []
    for row in rows:
        a, _, b, _ = row['box']
        groups = [cuts[k] for k in row['keys']]
        compound = len(groups) != 1 or len(groups[0]) != 1
        key = None if compound else style(model, groups[0])
        mark = None if key is None else order.setdefault(key, len(order))
        out.append(dict(style=mark, compound=compound, level=row['level'], wall=row['host'],
                        width=round(round(b-a, 7)*1000)))
    return out


def binding(labels, inputs):
    raw = json.dumps([labels, inputs], sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def verify(labels, result):
    if result['binding'] != binding(labels, result['inputs']):
        raise ValueError('Нарушена привязка групп к сечениям')


def extract(record):
    base = DIR/record['id']
    links, levels = [json.loads(base.with_suffix(f'.{s}.json').read_text())
                     for s in ('links', 'levels')]
    if not levels['source'] == links['source'] == record['sha256']:
        raise ValueError('Изменилась редакция')
    rows = levels['rows']
    cuts = {c['id']: c['fills'] for c in links['cuts']}
    model = model_for(record)
    inputs = observe(model, rows, cuts)
    styles = model.by_type('IfcWindowStyle')
    stats = dict(styles=len(styles), fixed=sum(s.Sizeable is False for s in styles))
    marks = limits(rows, 'level_z')
    if None in marks:
        raise ValueError('Нет отметки этажа')
    result = dict(source=record['sha256'], inputs=inputs, plane=sorted(hits(marks, BASE)),
                  binding=binding(levels, inputs), metadata=stats)
    base.with_suffix('.types.json').write_text(json.dumps(result, sort_keys=True)+'\n')
    print(record['id'], len(inputs), len(result['plane']), stats, flush=True)


if __name__ == '__main__':
    for record in projects():
        extract(record)

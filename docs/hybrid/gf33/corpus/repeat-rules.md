# Повтор ревизии D

[Проверено] Из корня дерева на bb475c5f с выпущенным [корпусом](README.md#повтор)
в tmp/gf33/corpus/site, Node 22 и Python проекта. Нужны каталоги houses и локальная
копия results.json из этой папки. Скрипт читает только новые синтетические
сцены и код. Элементы для 14 функций — номинальные прямоугольники по методике
[отчёта](rules.md). Конструктор HouseSpec используется только для отметок этажей.
Скрипт не выдаёт обучающий Sample и не проверяет его валидность.

```sh
d=docs/hybrid/gf33/corpus
mkdir -p tmp/gf33/audit
sed -n '/^```python$/,/^```$/p' "$d/repeat-rules.md" | sed '1d;$d' | python3
cmp tmp/gf33/audit/rules.tsv "$d/rules.tsv"
cmp tmp/gf33/audit/details.tsv "$d/details.tsv"
```

```python
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace as Obj
from genfacade import config, guidelines
from genfacade.schema import HouseSpec, ElementClass

def nominal(h):
    c = h['c']
    spec = HouseSpec.model_construct(floors=c['floors'], plinth_m=c['base'],
                                    floor_heights_m=[c['level']] * c['floors'])
    walls = []
    for w in h['walls']:
        elements = []
        for o in w['openings']:
            assert o['kind'] in {'entry','window','exit'}
            kind = ElementClass.WINDOW if o['kind']=='window' else ElementClass.DOOR
            elements.append(Obj(cls=kind, x_m=o['u']-o['width']/2, w_m=o['width'],
                                y_m=o['b']+c['base'], h_m=o['t']-o['b'],
                                floor=int(o['b']/c['level'])+1))
        walls.append(Obj(elements=elements, side=Obj(length_m=w['length'])))
    return Obj(facades=walls, spec=spec)

site = Path('tmp/gf33/corpus/site')
release = Path('docs/hybrid/gf33/corpus')
ids = json.loads((release/'results.json').read_text())['methods']['D']['ids']
files = sorted((site/'houses').glob('*/observed.json'))
assert [p.parent.name for p in files] == sorted(ids) and len(set(ids))==240
rules = config.load().guidelines.guideline
selected = [g for g in rules if {'all','ru-izhs'}.intersection(g.applies)]
skip = {'none','canopy_over_entrance','light_ratio','sill_under_window','head_to_eaves'}
values = defaultdict(list)
stats = defaultdict(Counter)
codes = defaultdict(Counter)
uncut = []
for path in files:
    s = json.loads(path.read_text())
    yard = json.loads((path.parent/'project.json').read_text())['yard']
    h = s['geometry']
    c,m = h['c'],h['metrics']
    sheet = nominal(h)
    for g in selected:
        if g.check not in skip:
            values[g.id].append(guidelines.CHECKS[g.check](g.params,sheet,None))
    for key in ['rooms','wings','fixed','upper','ridgeLock','site','activity','target',
                'lightGoal','casingFit','passages','operable','spacing','balanceGoal',
                'neighbours','sightlines','viewStudy','sunStudy','daylight','roofView',
                'lineStudy','screens','fold','bay','recess','keep','paletteTarget']:
        stats['input'][key] += int(bool(c.get(key)))
    for key in ['decks','details','projection','pediments','wingLinks','rooms','links',
                'shade','daylight','views','approach','roofView','neighbours','lines']:
        stats['metrics'][key] += int(bool(m.get(key)))
    for key in ['composition','order','rhythm','gableForm','ridgeAt']:
        stats[key][c.get(key)] += 1
    stats['roof'][c['plan'],c['roof']] += 1
    if c['plan'] in ['court','wing'] and c['roof']=='gable':
        assert len(h['planes'])==2 and all(b==0 for a,b,d in h['planes'])
        if c['plan']=='court':
            xx = sorted(set(x for x,y in h['pts']))
            assert len(xx)==4 and xx[1]<c['width']*c['ridgeAt']<xx[2]
    stats['roles'][h['brief']['assumed']] += 1
    stats['layout'][h['choice']['selected']] += 1
    stats['priority'][yard.get('priority') if 'row' not in yard else 'row'] += 1
    stats['decks'][len(h['decks'])] += 1
    uncut.append(not any(p.get('cut') for p in h['decor']['parts']))
    stats['applied']['cut'] += int(not uncut[-1])
    stats['applied']['noWindowWall'] += int(m['noWindows']>0)
    stats['applied']['neighbourSun'] += int(s['garden']['sun']!=s['garden']['sunWithoutNeighbours'])
    for name in ['requested','applied','skipped']:
        codes[name].update(set(s['house'][name]))
    for name in ['missed','indirect']:
        first,second = ('requested','applied') if name=='missed' else ('applied','requested')
        codes[name].update(set(s['house'][first])-set(s['house'][second]))
print('all, scope, nominal',len(rules),len(selected),len(values))
for k,xx in values.items():
    assert len(xx)==240
    print(k,sum(bool(x) and all(x) for x in xx),sum(bool(x) for x in xx),
          sum(map(sum,xx)),sum(map(len,xx)))
for k,v in stats.items():
    print(k,dict(v))
for k,v in codes.items():
    print(k,len(v),v.total())

weights = json.loads(Path('tools/hybrid/fresh/synth/library.json').read_text())['layout']['weights']
effects = Counter()
for path in files:
    h = json.loads(path.read_text())['geometry']
    choice = h['choice']
    rows = [r for r in choice['candidates'] if 'loss' in r]
    assert len(choice['candidates'])==5 and all(r['outside']==0 for r in rows)

    def cost(r, omit):
        return sum(v*weights[k] for k,v in r['loss'].items() if k != omit)

    assert all(abs(cost(r,None)-r['score'])<1e-12 for r in rows)
    first = min(rows,key=lambda r: cost(r,None))
    assert first['name']==choice['selected']
    for key in weights:
        best = min(rows,key=lambda r: cost(r,key))
        effects[key] += int(best!=first)
        effects[key+' strict'] += int(cost(first,key)-cost(best,key)>1e-12)
print('effect',dict(effects))

catalog = json.loads(subprocess.check_output([
    'node','--input-type=module','-e',
    "import {catalog21} from './tools/hybrid/fresh/synth/registry21.mjs'; console.log(JSON.stringify(catalog21))"
]))
assert set(i for i,*_ in catalog)==set(range(1,184))
assert not codes['indirect'] and codes['missed']==codes['skipped']
table = ['id\tгруппа\tназвание\tзапрошено\tприменено\tбез применения']
by_group = defaultdict(Counter)
for i,family,_,name in catalog:
    req,use = codes['requested'][i],codes['applied'][i]
    by_group[family].update(total=1,requested=int(req>0),applied=int(use>0))
    table.append(f'{i}\t{family}\t{name}\t{req}\t{use}\t{req-use}')
for group,v in by_group.items():
    print(group,dict(v))
Path('tmp/gf33/audit/details.tsv').write_text('\n'.join(table)+'\n')

plain = Counter()
for path in files:
    h = json.loads(path.read_text())['geometry']
    c = h['c']
    plain['blank'] += int('blank' in h['brief']['roles'])
    plain['streetRooms'] += int(h['metrics']['streetRooms']['front']['applicable'])
    if c['plan']=='bar' and not c['wings'] and c['roof']=='gable' and not c.get('gableForm'):
        assert len(h['planes'])==2 and all(b==0 for a,b,d in h['planes'])
        plain['simple'] += 1
        plain['short'] += int(c['width']>c['depth'])
print(plain)

table = ['id\tформулировка свода\tобласть\tпроверка Python\tuse Python\tзамер D\tдома\tслучаи\tдома без cut']
def ratio(xx):
    return f'{sum(bool(x) and all(x) for x in xx)}/{sum(bool(x) for x in xx)}'

for g in rules:
    status = ('иная область' if g not in selected else
              'без функции' if g.check=='none' else
              'вне проекции' if g.check in skip else 'после отбора')
    result = ['—']*3
    if g.id in values:
        xx = values[g.id]
        result = [ratio(xx), f'{sum(map(sum,xx))}/{sum(map(len,xx))}',
                  ratio([x for x,b in zip(xx,uncut,strict=True) if b])]
    row = [g.id,' '.join(g.text.split()),','.join(g.applies),g.check,','.join(g.use) or '—',status,*result]
    table.append('\t'.join(row))
Path('tmp/gf33/audit/rules.tsv').write_text('\n'.join(table)+'\n')
```

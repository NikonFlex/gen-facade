# Повтор сравнения перепадов окон

[Опыт и ограничения](room-edges.md) · [Входные измерения](room-edges.tsv) · [Пары](room-edge-pairs.tsv) · [Ошибки](room-edge-results.tsv)

[проверено] Из корня проекта на 4c930ba, Python 3.12 и NumPy. Расчёт воспроизводит таблицы по размеченным окнам. Для проверки исходной разметки нужны PDF из отчёта. Команда перезаписывает два одноимённых результата только в tmp/781/transfer. Незначительные расхождения последних знаков зависят от реализации линейной алгебры.

```bash
python3 - <<'PY'
import csv
from collections import defaultdict, Counter
from itertools import combinations
from math import log, sqrt
from pathlib import Path
import numpy

data = Path('docs/ijs/room-edges.tsv')
out = Path('tmp/781/transfer')
out.mkdir(exist_ok=True, parents=True)
with data.open() as f:
    rows = list(csv.DictReader(f, delimiter='\t'))
extra = {'CentralCoast', 'SanDiego'}
groups = sorted({r['group'] for r in rows} - extra)
methods = {'zero': [], 'width': [0], 'wet': [1], 'both': [0,1], 'bed': [0,1,2], 'wet_median': None}


def features(r, sauna):
    wet = r['role'] == 'sanitary' or (sauna and r['role'] == 'sauna')
    return numpy.array([log(float(r['width_mm'])), wet, r['role'] == 'bed'])


def measure(r, edge):
    height = float(r['height_mm'])
    if edge == 'height':
        return height
    return float(r['sill_mm']) + (height if edge == 'head' else 0)


def pairs(sample, edge, sauna):
    walls = defaultdict(list)
    for r in sample:
        if edge == 'height' or r['sill_mm'] != 'NA':
            walls[r['group'], r['project'], r['floor'], r['wall']].append(r)
    walls = {k: v for k,v in walls.items() if len(v) > 1}
    per_house = Counter(k[:2] for k in walls)
    per_group = Counter(k[0] for k in per_house)
    result = []
    for k, windows in walls.items():
        n = len(windows)
        weight = 2 / (n * (n-1) * per_house[k[:2]] * per_group[k[0]])
        for i,j in combinations(windows,2):
            x = features(j, sauna) - features(i, sauna)
            y = measure(j, edge) - measure(i, edge)
            result.append((k[0], i['id'], j['id'], x, y, weight))
    return result


def contrast_median(train):
    values = sorted((x[1]*y,w) for _,_,_,x,y,w in train if x[1])
    half = sum(w for _,w in values)/2
    acc = 0
    for i, (val,w) in enumerate(values):
        acc += w
        if abs(acc-half)<1e-10:
            return (val+values[i+1][0])/2
        if acc>half:
            return val
    raise ValueError('No mixed pairs')


def estimate(train, cols):
    if cols is None:
        return numpy.array([0,contrast_median(train),0])
    if not cols:
        return numpy.zeros(3)
    x = [r[3][cols] * sqrt(r[5]) for r in train]
    y = [r[4] * sqrt(r[5]) for r in train]
    beta, _, rank, _ = numpy.linalg.lstsq(x, y, rcond=None)
    if rank < len(cols):
        return numpy.full(3, numpy.nan)
    full = numpy.zeros(3)
    full[cols] = beta
    return full


def evaluate(ps, active, save, edge):
    errors = {}
    for g in active + sorted(extra):
        test = [r for r in ps if r[0] == g]
        if not test:
            continue
        train = [r for r in ps if r[0] != g and r[0] in active]
        assert abs(sum(r[5] for r in test) - 1) < 1e-8
        predictions = [estimate(train, cols) for cols in methods.values()]
        total = numpy.zeros(len(methods))
        for _, i, j, x, y, w in test:
            p = numpy.array([b @ x for b in predictions])
            total += w * abs(p-y)
            if save:
                details.append([edge,g,i,j,round(w,10),round(y,3),*p.round(5)])
        errors[g] = total
    errors['macro'] = numpy.mean([errors[g] for g in active],axis=0)
    return errors


def variants():
    yield 'main', rows, groups
    yield 'sauna', rows, groups
    yield 'exclude_RU12', [r for r in rows if r['project'] != 'RU-12'], groups
    yield 'positive_sill', [r for r in rows if r['sill_mm']=='NA' or float(r['sill_mm'])>0], groups
    for g in groups:
        yield 'remove_'+g, rows, [k for k in groups if k!=g]


def write(name, header, values):
    with (out / (name+'.tsv')).open('w') as f:
        writer = csv.writer(f, delimiter='\t', lineterminator='\n')
        writer.writerow([*header.split(), *methods])
        for row in values:
            writer.writerow(['NA' if str(x)=='nan' else x for x in row])


details, scores = [], []
for mode, sample, active in variants():
    for edge in ['head','sill','height']:
        ps = pairs(sample, edge, mode=='sauna')
        results = evaluate(ps, active, mode=='main', edge)
        for g, v in results.items():
            if mode=='main' or g=='macro':
                scores.append([mode,edge,g,*v.round(5)])
write('room-edge-results','scenario target held_out', scores)
write('room-edge-pairs','target held_out i j weight actual_mm', details)
PY
diff -u docs/ijs/room-edge-results.tsv tmp/781/transfer/room-edge-results.tsv
diff -u docs/ijs/room-edge-pairs.tsv tmp/781/transfer/room-edge-pairs.tsv
```

**Дополнительная проверка с общей верхней отметкой.** В строках height таблицы пар взять отрицательное значение прогноза both. Сопоставить со значением actual_mm в строках sill по held_out, i, j. Суммировать абсолютные ошибки с весами weight внутри каждой группы. Для основного результата усреднить пять сумм без CentralCoast и SanDiego. У SanDiego нет численных отметок низа в исходной разметке.

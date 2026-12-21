# Что меняется между галереей 3.1 и пилотом 3.3

[Проверено 21.12.2026] В пилоте часть деталей отсутствует уже в параметрах дома, часть сохраняется в файле и теряется при просмотре. Смена записи JSON на более короткую с тем же содержимым не добавит ни тех, ни других.

| Признак | Галерея 3.1, 120 домов | Пилот 3.3, 1 000 домов |
|---|---:|---:|
| Профили / основные материалы, разных | 24 / 20 | 12 / 19 |
| Дома с диагональным ребром основного контура | 45 | 0 |
| Желоба / водосточные трубы, домов | 112 / 109 | 0 / 0 |
| Дымовые трубы / двускатные люкарны, домов | 34 / 1 | 0 / 0 |

**3.1.** [Проверено] Все ссылки галереи совпали с проектами соответствующих свободных пулов. В [проекте 2.5](../../../../tools/hybrid/fresh/synth/project25.mjs#L6-L24) есть параметры дома, двора, камеры и фокуса. В 82 проектах задана площадка через `deck` или `decks`, в том числе в 30 балкон через `deck`. Включение текстур приходит из [умолчаний каталога](../../../../tools/hybrid/fresh/synth/core.mjs#L75-L79). Из 3 102 запрошенных кодов деталей применены 2 326, пропущены 776. Всего 114 разных применённых кодов, на дом от 10 до 26, медиана 20. В таблице учтены [применённые коды](../../../../tools/hybrid/fresh/synth/check31.mjs#L34-L43) из [реестра деталей](../../../../tools/hybrid/fresh/synth/registry21.mjs#L121-L137), каждый максимум раз на дом.

**3.3.** [Проверено] Во всех ответах [шага 1](../../../../tools/hybrid/fresh/pilot33/text.py#L64-L78) заданы этажность, крыша и профиль, словарь материалов пуст. В полном доме [генератор выбирает](../../../../genfacade/datasets/synthetic/house.py#L59-L84) также материалы, палитру и обрамления. Желоба, трубы, кровельные окна, люкарны и крыши крылец сохраняют [умолчания схемы](../../../../genfacade/schema.py#L892-L928). Во всех `house.json` массивы `items` пусты. На листах при этом 687 домов с крыльцом, 512 с козырьком и 332 со ставнями. [Именованные переплёты отключены](../../../../tools/hybrid/fresh/pilot33/generate.py#L15-L22), [деление по строкам и столбцам сохраняется](../../../../genfacade/render/svg.py#L1148-L1176).

[Проверено] При `wall_decor=null` [декор определяется стилем](../../../../genfacade/render/decor.py#L58-L65). У 442 домов он попал в [SVG](../../../../genfacade/render/svg.py#L731-L742) и [3D](../../../../genfacade/render/house3d.py#L402-L412). У 277 есть руст, у 115 фахверк, у 50 пилястры. Во всех проектах есть образцы текстур. [Упрощённая схема](../../../../tools/hybrid/fresh/pilot33/index.html#L195-L230) пропускает декор и текстуры, показывает рельеф прямоугольниками без его глубины. Например, у `tmp/gf33/site/projects/rect-033702/` в `facades.svg` и `house.json` по 77 элементов фахверка.

**Ограничения.** [Проверено] В [отобранной галерее](../../../../tools/hybrid/fresh/synth/rank31.mjs#L29-L40) по пять карточек на профиль, в [пилоте](../README.md) последовательные принятые дома. Коды деталей и классы разметки различаются. По этим сериям нельзя оценить выигрыш качества или приписать разницу синтаксису. Перенос диагональных стен требует отдельного решения для [осевых прямоугольников плана](../../../../genfacade/schema.py#L991-L999). Для сравнения визуализации стоит сначала показать один и тот же дом с сохранёнными материалами и декором.

## Повтор без сборки

[Проверено] В `tmp/gf31/site/gallery/` открыть `a2-1.webp` (хай-тек), `a9-1.webp` (фахверк) и `a22-4.webp` (балкон над входом). Для перехода к проекту использовать `href` карточки относительно `gallery/index.html`. Команда из корня читает обе локальные выгрузки.

<details><summary>Подсчёт в памяти</summary>

```sh
python3 - <<'PY'
import json, statistics
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

g, p = (Path(f'tmp/gf{v}/site') for v in (31, 33))
def read(path):
    return json.loads(path.read_text())
def diagonal(ring):
    return any(abs(x-u)>1e-6 and abs(y-v)>1e-6
               for (x,y),(u,v) in zip(ring, ring[1:]+ring[:1]))

cards = read(g/'gallery/projects.json')
lib = read(g/'catalog.json')
inputs, applied, counts = [], Counter(), []
for card in cards:
    project = json.loads(unquote(card['href'].split('#gf25=')[1]))
    pool = read(g/f"pools/free-{card['style']}.json")['pool']
    match, = [r for r in pool if r['project'] == project]
    assert all(match[k] == card[k] for k in ('applied','skipped','openings'))
    inputs.append(project['input'])
    applied.update(card['applied'])
    counts.append(len(card['applied']))
print(len(cards), Counter(c['style'] for c in cards), len({i['material'] for i in inputs}))
print(sum(diagonal(i.get('points') or lib['plans'][i['plan']]['points']) for i in inputs))
print(Counter(i['deck'] for i in inputs), sum(i['deck']!='none' or bool(i.get('decks')) for i in inputs))
print(sum(len(i['decor']['items']) for i in inputs), sum(len(c['skipped']) for c in cards))
print(len(applied), applied.total(), min(counts), statistics.median(counts), max(counts))
print({k:applied[k] for k in (114,116,117,125)})
assert all('texture' not in i for i in inputs) and lib['defaults']['texture']

stats, styles, materials, classes, decor = Counter(), set(), set(), Counter(), Counter()
for r in read(p/'rows.json'):
    data = read(p/'synthetic'/(r['id']+'.json'))
    root = p/'projects'/r['id']
    h = read(root/'house.json')
    sheet = data['sheet']
    s = sheet['spec']
    styles.add(s['style'])
    materials.add(next(m['kind'] for m in s['materials'] if m['id']=='main'))
    classes.update({e['cls'] for w in sheet['facades'] for e in w['elements']})
    decor.update({w['decor_kind'] for w in h['walls']})
    assert not any(s[k] for k in ('chimneys','gutters','skylights','dormers','porch_roofs'))
    assert s['window_grid'] is None and s['wall_decor'] is None and not any(h['items'].values())
    n = (root/'facades.svg').read_text().count('data-decor=')
    stats.update(houses=1, diagonal=diagonal(data['plan']['outline']), svg=n>0,
                 decor3d=any(w['decor'] for w in h['walls']), textures=bool(h['swatches']))
    if r['seed']==33702:
        print(n, sum(len(w['decor']) for w in h['walls']))
print(stats, len(styles), len(materials), classes, decor)
for part in ('train','val'):
    for line in (p/(part+'.jsonl')).open():
        patch = json.loads(json.loads(line)['messages'][-1]['content'])['patch']
        assert patch.pop('materials') == {} and set(patch)=={'floors','style','roof_kind'}
PY
```

</details>

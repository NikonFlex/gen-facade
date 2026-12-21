# Конструктивная согласованность синтетики · gf#854

## Протокол до замеров

[Проверено по коду на 47eb2336] [check31](../../../tools/hybrid/fresh/synth/check31.mjs)
проверяет конечность чисел, наличие входа и окон, сборку листа, стыки крыльев
и стойки дополнительных нижних площадок.
[core](../../../tools/hybrid/fresh/synth/core.mjs) проверяет номинальные проёмы до
применения декора. [decks](../../../tools/hybrid/fresh/synth/decks.mjs) проверяет
соответствие двери площадке, [wings](../../../tools/hybrid/fresh/synth/wings.mjs)
формирует контур с пристройками. Замену ограждений делает
[decor21](../../../tools/hybrid/fresh/synth/decor21.mjs).
Проверяем результат сборки независимо от этих предикатов.

1. Взять все 1 778 принятых попыток 24 профилей свободной серии 3.1.
   Проверить SHA-256 каталога и 24 серий по [реестру](results.json) через
   [pool32](../../../tools/hybrid/fresh/pool32.mjs), повторить generate со всем
   оформлением, сверить результат check31 с каждой записью. Повторные объёмы
   не считать независимыми зданиями. Дать таблицы реально встретившихся
   сочетаний этажности, основной крыши, крыльев, балкона и террасы.
2. В метрах, допуск 1e-6 м и 1e-6 м². Сопоставить заявленные этажи с контурами
   и карнизом, проверить валидность полигонов, пересечение крыльев с коробкой
   и друг с другом по площади, длину контакта и состав поэтажных контуров
   из объединения частей. Отдельные верхние планы считать отдельно.
3. Спроецировать треугольники крыши из 3D на план. Замерить непокрытую площадь,
   избыток за контуром и двойное покрытие через сумму площадей и объединение.
   Сравнить отметки поверхностей с верхом внешних стен в середине каждого
   отрезка профиля. Вертикальные грани не участвуют в покрытии.
4. Для каждой стены построить полигон от пола до верха, вычесть примыкание крыла.
   Взять фактические вырезы из оформленного дома, иначе номинальные прямоугольники.
   Проверить включение, попарное пересечение, пересечение границы этажей
   без признака второго света, этаж и высоту порога каждой двери.
5. Сопоставить плиты с габаритами и отметками площадок, двери с полосой
   контакта плиты, проверить наличие ограждений или замены у балконов.
   На входе проверить четыре опоры плиты, непрерывную цепочку проступей
   до земли с равным подъёмом не больше внутреннего параметра step.
   Проверить пересечения деталей на входной стене с прямой призмой перед
   дверью шириной проёма, высотой 2 м и глубиной до края плиты.
   Детали самой двери учитывать отдельно. Пересечение является сигналом
   к разбору, оно не доказывает невозможность прохода.

Это аудит геометрии, он не устанавливает несущую способность, пригодность
для строительства, безопасность или соответствие нормативам. Если признак
не представлен, проверки на намеренно повреждённой копии не увеличивают
эмпирического покрытия серии.

## Уточнение после первых наблюдений

[Проверено первым запуском] В 4/20 у основной кровли обнаружился пропуск.
[Сцена](../../../tools/hybrid/fresh/synth/scene.mjs#L100) выводит тела надстроек
отдельно. Для всех пропусков повторно сгенерировать дом и проверить покрытие
с проекциями `rooftop.solids`. Их собственные верх и низ нельзя включать
в счётчик двойного покрытия. На входе 1/2 деталь 100 оказалась настилом.
Вторично разбить все пересечения на собственную дверь (59–73),
настил (98–100 по [deck21](../../../tools/hybrid/fresh/synth/deck21.mjs)) и прочие.
Для настилов показать высоту, для прочих привести конкретные детали.

## Что обнаружено

[Проверено полным запуском, команды и исходники ниже] Все 25 хешей совпали,
повторная генерация и сверка check31 прошли на 1 778 попытках. У них
1 773 разные сигнатуры объёма по определению check31. Единица всех таблиц
— принятая попытка. Пропущенные фильтром 3.1 дома здесь не исследовались.

| Основная крыша | 1 этаж | 2, без крыла и балкона | 2, только балкон | 2, только крыло | 2, крыло и балкон |
|---|---:|---:|---:|---:|---:|
| Плоская | 66 | 52 | 29 | 3 | 1 |
| Односкатная | 110 | 66 | 31 | 4 | 2 |
| Двускатная, включая варианты | 620 | 375 | 197 | 34 | 6 |
| Вальмовая | 93 | 45 | 21 | 16 | 7 |
| Всего | 889 | 538 | 278 | 57 | 16 |

| Этажей | Без террасы и балкона | Терраса | Балкон | Терраса и балкон |
|---|---:|---:|---:|---:|
| 1 | 279 | 610 | 0 | 0 |
| 2 | 281 | 314 | 120 | 174 |

У всех 73 крыльев один этаж, по крышам 28 двускатных, 27 плоских и
18 односкатных. Ошибок поэтажных контуров, карниза, площади наложения
и длины примыкания не найдено. Отдельных верхних планов и сочетаний
нескольких крыльев нет. [Состав предложений](../../../tools/hybrid/fresh/synth/proposals31.mjs)
заранее ограничивает выбор крыльев двухэтажным прямоугольным домом.

**Крыша.** По 17 536 серединам отрезков высота хотя бы одного
треугольника совпала с верхом стены. В плане не найдено избытка и
двойного покрытия основной сети. На восьми домах её проекция оставила
от 0,806 до 5,136 м² открытыми. Например, на 4/20 из 72 м² не хватало
4,752 м². При добавлении трёх окон 124 и пяти надстроек 125/126
(по одной детали на дом) остаток во всех восьми равен нулю.
Экспорт только массива `roofTriangles` теряет эти части.
Проекция не проверяет герметичность шва или замкнутость сетки.

**Стены и вход.** Среди 26 783 проёмов с учётом 139 подмен контуров
вырезами не обнаружено пересечений друг с другом, выходов за пределы
стен и необозначенных пересечений границы этажей. У 2 165 площадок,
включая 294 балкона, нашлись плита и соответствующая дверь. Проверки
входных опор и лестниц прошли у всех 1 778 домов. У 406 включён параметр
`canopy`. На всех входах в призму прохода попала сама дверь, ещё у 583
попал настил на высоту 16, 22 или 24 мм (113, 228 и 242 дома соответственно).
Остальных пересечений деталей передней стены не найдено. Например,
на 1/2 обнаружена плитка 100 высотой 16 мм. Значит, нулевая отметка
плиты не гарантирует нулевой перепад чистого пола. Открывание полотна,
маршрут по участку, узлы крепления балкона, непрерывность и прочность
ограждений здесь не проверялись.

**Попытка опровергнуть проверку.** Семь отдельных копий 1/1 дали
ожидаемые сигналы после удаления треугольника или изменения на 1 мм
опоры, ступени, порога, верха стены, нижней границы окна или контура
этажа. На изменённых входах генератор отдельно отказал для двухэтажного
крыла у двухэтажного дома, балкона у одноэтажного, навеса под верхней
площадкой и входа на углу. Эти контрольные случаи исключены из таблиц.

**Вывод.** Для проверенных комбинаций согласованы внешние габариты
коробки, проёмов и площадок с оговоркой об отметке настила. Для переноса
нужны фактические вырезы, отдельные тела надстроек и чистовые поверхности.
Малая представленность части сочетаний (одна плоская крыша с крылом
и балконом) исключает оценку надёжности по ним. Для инженерного расчёта
данных о нагрузках, соединениях и свойствах конструкций недостаточно.

## Локальный повтор

Node 22.23.3, Python 3.12.3, Shapely 2.2.0. Из каталога Three.js нужен
только код библиотеки. SHA-256 `three.module.js` равен
`76dea8151bc9352aef3528b4262e249b2604f62543828328db978d060d61a495`.
У объединения треугольников шаг округления 1e-9 м, отброшены проекции
площадью до 1e-10 м². Знак третьей координаты сцены меняется при переходе
в план. Код ниже распаковывается только в каталог опыта.

```sh
export PATH=/root/dev/gen-facade/.venv/bin:$PATH
out=tmp/gf32/construction
mkdir -p "$out"
three=/root/dev/gen-facade-hybrid/tmp/hybrid/fresh/handout/volumes
python - <<'PY'
from pathlib import Path
import re
doc = Path("docs/hybrid/gf32/construction32.md").read_text()
for name, code in re.findall(r"^#### ([a-z]+\.(?:py|mjs))\n\n```\w+\n(.*?)^```", doc, re.S|re.M):
    (Path("tmp/gf32/construction") / name).write_text(code)
PY
node "$out/read.mjs" "$three" >"$out/houses.jsonl"
python "$out/check.py" <"$out/houses.jsonl" >"$out/audit.jsonl"
node "$out/extra.mjs" "$out/audit.jsonl" >"$out/extra.jsonl"
node "$out/negative.mjs"
(cd "$out" && python summary.py && python diagnose.py && sha256sum audit.jsonl)
```

Контрольный SHA-256 `audit.jsonl` равен
`237e2556aea845d15caea140ce9b35c95dbd81a0fa63d25cec966cfd21f1171a`.

<details>
<summary>Одноразовые скрипты аудита</summary>

#### read.mjs

```js
import assert from 'node:assert/strict';
import {catalog,freePool,hash} from '../../../tools/hybrid/fresh/pool32.mjs';
import {generate,roofTriangles} from '../../../tools/hybrid/fresh/synth/core.mjs';
import {check31} from '../../../tools/hybrid/fresh/synth/check31.mjs';
const T=await import(process.argv[2]+'/three.module.js');
const site='tmp/gf31/site', lib=catalog(site);
let n=0;
for(let style=1;style<=24;style++)for(const r of freePool(site,style)){
 const h=generate(lib,structuredClone(r.project.input));
 for(const [k,v] of Object.entries(check31(h)))assert.deepEqual(v,r[k]);
 const {pts,c,r:rules,eaves,walls,blocks,storeys,platforms,decks}=h;
 const parts=(h.decor?.parts??[]).filter(p=>p.wall===0||p.cut||p.replacesRail!=null);
 console.log(JSON.stringify({key:style+'/'+r.id,signature:hash(r.signature),c,rules,pts,eaves,walls,blocks,storeys,platforms,decks,parts,roof:roofTriangles(h,T)}));
 n++;
}
assert.equal(n,1778);
```

#### check.py

```python
import json
import math
import sys
from itertools import combinations

from shapely import Polygon, box, union_all

E = 1e-6


def at(t, x, z):
    (a, h, b), (c, i, d), (e, j, f) = t
    D = (d - f) * (a - e) + (e - c) * (b - f)
    if abs(D) < 1e-10:
        return
    m = ((d - f) * (x - e) + (e - c) * (-z - f)) / D
    n = ((f - b) * (x - e) + (a - e) * (-z - f)) / D
    if min(m, n, 1 - m - n) >= -1e-8:
        return h * m + i * n + j * (1 - m - n)


def audit(h):
    c = h["c"]
    r = h["rules"]
    L = c["level"]
    F = c["floors"]
    wings = h["blocks"]
    err = {}

    def bad(test, name, data=True):
        if test:
            err.setdefault(name, data)

    ring = Polygon(h["pts"])
    s = h["storeys"]
    p = [Polygon(b["pts"]) for b in wings]
    bad(len(s) != F or abs(h["eaves"] - L * F) > E, "floors")
    for b, a in zip(wings, p):
        length = b["to"] - b["from"]
        bad(
            b["floors"] >= F or abs(a.boundary.intersection(ring.boundary).length - length) > E,
            "joint",
        )
    for a, b in combinations([ring] + p, 2):
        bad(a.intersection(b).area > E, "overlap")
    for f, story in enumerate(s, 1):
        poly = Polygon(story["pts"])
        expected = union_all([ring] + [a for a, b in zip(p, wings) if b["floors"] >= f])
        bad(
            not poly.is_valid
            or f != story["floor"]
            or expected.symmetric_difference(poly).area > E,
            "storey",
        )
    footprint = Polygon(s[0]["pts"])
    shade = [Polygon([(x, -z) for x, y, z in t]) for t in h["roof"]]
    shade = [a for a in shade if a.area > 1e-10]
    cover = union_all(shade, grid_size=1e-9)
    for k, A in [
        ("missing", footprint.difference(cover).area),
        ("excess", cover.difference(footprint).area),
        ("doubled", sum(a.area for a in shade) - cover.area),
    ]:
        bad(A > E, k, A)
    cuts = {(g["wall"], g["opening"]): Polygon(g["cut"]) for g in h["parts"] if "cut" in g}
    doors = []
    n = 0
    segments = 0
    for w in h["walls"]:
        i = w["index"]
        W = w["length"]
        top = w["top"]
        join = w.get("join")
        for (u, y), (v, t) in zip(top, top[1:]):
            if v - u < E:
                continue
            segments += 1
            q = (v + u) / (2 * W)
            x, z = [a + q * (b - a) for a, b in zip(w["start"], w["end"])]
            delta = min(
                (abs((t + y) / 2 - a) for tri in h["roof"] if (a := at(tri, x, z)) is not None),
                default=None,
            )
            bad(delta is None or delta > E, "profile", [i, x, z, delta])
        base = [(0, 0)]
        if join:
            base += [(join["from"], 0), *join["top"], (join["to"], 0)]
        face = Polygon(base + [(W, 0)] + top[::-1])
        holes = []
        for j, o in enumerate(w["openings"]):
            n += 1
            a = o["u"] - o["width"] / 2
            b = a + o["width"]
            hole = cuts.get((i, j), box(a, o["b"], b, o["t"]))
            bad(hole.difference(face).area > E, "outside", [i, j])
            left, lo, right, hi = hole.bounds
            bad(
                not o.get("doubleHeight") and any(lo + E < k * L < hi - E for k in range(1, F)),
                "floorCross",
                [i, j],
            )
            bad(lo < -E or lo >= L * w.get("floors", F), "level")
            if o["kind"] != "window":
                doors.append((i, o["kind"], lo, left, right))
            holes.append(hole)
        for a, b in combinations(holes, 2):
            bad(a.intersection(b).area > E, "holes", [i])
    decks = h["decks"]
    bad(len(doors) != len(decks) or sum(d[1] == "entry" for d in doors) != 1, "count")
    for d in decks:
        A = d["span"]
        P = d["projection"]
        f = d["floor"]
        B = (f - 1) * L
        boxes = [b for b in h["platforms"] if b["deck"] == d["id"]]
        slabs = [b for b in boxes if b["role"] == "accent"]
        bad(f > F or abs(d["base"] - B) > E or len(slabs) != 1, "slab")
        if len(slabs) != 1:
            continue
        slab = slabs[0]
        x, y, z = slab["center"]
        a, b, g = slab["size"]
        mid = [sum(row) / 4 for row in zip(*d["pts"])]
        bad(
            max(
                abs(a - A),
                abs(b - r["slab"]),
                abs(g - P),
                abs(y + b / 2 - B),
                math.dist(mid, (x, -z)),
            )
            > E,
            "plate",
        )
        bad(
            sum(
                i == d["wall"]
                and k == d["kind"]
                and abs(lo - B) < E
                and l >= d["u"] - A / 2 - E
                and m <= d["u"] + A / 2 + E
                for i, k, lo, l, m in doors
            )
            != 1,
            "access",
        )
        if f > 1:
            bad(
                not (
                    any(s["role"] == "trim" for s in boxes)
                    or any(t.get("replacesRail") == d["id"] for t in h["parts"])
                ),
                "rail",
            )
        if d["kind"] != "entry":
            continue
        posts = []
        stairs = []
        for t in boxes:
            if t["role"] != "plinth":
                continue
            u, v, w = t["center"]
            m, l, k = t["size"]
            bad(abs(v - l / 2 + c["base"]) > E, "soil")
            if w < P:
                posts.append((u, w))
                bad(
                    max(abs(v + l / 2 + b), abs(u - x) + m / 2 - A / 2, abs(w - z) + k / 2 - P / 2)
                    > E,
                    "posts",
                )
            else:
                stairs.append((w - k / 2, w + k / 2, v + l / 2, u, m))
        bad(len(set(posts)) != 4, "supports")

        for start, end, ht, u, m in sorted(stairs):
            bad(
                max(abs(start - P), abs(u - x), abs(m - min(A, 2)), abs(end - start - r["tread"]))
                > E,
                "stair",
            )
            P = end
        heights = [0] + [t[2] for t in sorted(stairs)] + [-c["base"]]
        rises = [a - b for a, b in zip(heights, heights[1:])]
        bad(min(rises) <= 0 or max(rises) > r["step"] + E or max(rises) - min(rises) > E, "rise")
        for i, k, lo, l, m in doors:
            if k != "entry":
                continue
            for t in h["parts"]:
                if t["wall"] != i or min(t["z"] + t["depth"], g) - max(0, t["z"]) <= E:
                    continue
                area = Polygon(t["points"]).intersection(box(l, 0, m, 2)).area
                part = t.get("id", 0)
                bad(area > E, "door" if 59 <= part <= 73 else "passage", [part, t["key"], area])
    return dict(
        key=h["key"],
        signature=h["signature"],
        floors=F,
        roof=c["roof"],
        upper=bool(c.get("upper")),
        wing=",".join(b["roof"] for b in wings),
        deck=c["deck"],
        canopy=c["canopy"],
        decks=len(decks),
        balconies=sum(d["floor"] > 1 for d in decks),
        n=n,
        cuts=len(cuts),
        segments=segments,
        err=err,
    )


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(audit(json.loads(line))))
```

#### extra.mjs

```js
import {readFileSync} from 'node:fs';
import {catalog,freePool} from '../../../tools/hybrid/fresh/pool32.mjs';
import {generate} from '../../../tools/hybrid/fresh/synth/core.mjs';
const site='tmp/gf31/site', lib=catalog(site);
for(const line of readFileSync(process.argv[2],'utf8').trim().split('\n')){
 const {key,err}=JSON.parse(line);
 if(!err.missing)continue;
 const [s,id]=key.split('/').map(Number);
 const r=freePool(site,s).find(r=>r.id===id);
 const h=generate(lib,structuredClone(r.project.input));
 const feature=h.decor?.rooftop;
 console.log(JSON.stringify({key,id:feature?.id,triangles:(feature?.solids??[]).flatMap(s=>s.triangles)}));
}
```

#### negative.mjs

```js
import {catalog,freePool} from '../../../tools/hybrid/fresh/pool32.mjs';
import {generate,Constraint} from '../../../tools/hybrid/fresh/synth/core.mjs';
const lib=catalog('tmp/gf31/site'),pool=freePool('tmp/gf31/site',1);
const [a,b]=[1,2].map(id=>pool.find(r=>r.id===id).project.input);
for(const [input,patch] of [[a,{wings:[{...a.wings[0],floors:2}]}],[b,{deck:'balcony'}],[a,{deck:'both',canopy:true}],[a,{entryAt:0}]]){
 try{generate(lib,{...structuredClone(input),...patch});throw Error('Missing refusal')}
 catch(e){if(!(e instanceof Constraint))throw e;console.log(e.message)}
}
```

#### summary.py

```python
import json
from collections import Counter

r = [json.loads(line) for line in open("audit.jsonl")]
print(len(r), len(set(a["signature"] for a in r)))
print(Counter(k for a in r for k in a["err"]))
for k in sorted({k for a in r for k in a["err"]}):
    print(k, next((a["key"], a["err"][k]) for a in r if k in a["err"]))
print(Counter(a["err"]["passage"][0] for a in r if "passage" in a["err"]))
for k in ("n", "cuts", "decks", "canopy", "balconies", "upper", "segments"):
    print(k, sum(a[k] for a in r))
for f in [1, 2]:
    for k in ("roof", "wing", "deck"):
        print(f, k, Counter(a[k] for a in r if a["floors"] == f))
for k in ["flat", "hip", "shed", "gable"]:
    print(
        k,
        Counter((a["floors"], bool(a["wing"]), bool(a["balconies"])) for a in r if a["roof"] == k),
    )
```

#### diagnose.py

```python
import json
from collections import Counter
from copy import deepcopy

from check import E, Polygon, audit, box, union_all

extras = {r["key"]: r for r in map(json.loads, open("extra.jsonl"))}
count = Counter()
heights = set()
remains = {}
examples = {}
sizes = []
for line in open("houses.jsonl"):
    h = json.loads(line)
    key = h["key"]
    if key in extras:
        feat = extras[key]
        shade = [Polygon([(x, -z) for x, y, z in t]) for t in h["roof"] + feat["triangles"]]
        cover = union_all([a for a in shade if a.area > 1e-10], grid_size=1e-9)
        A = Polygon(h["storeys"][0]["pts"]).difference(cover).area
        count["roof", feat.get("id")] += 1
        sizes.append(A)
        if A > E:
            remains[key] = A
    o = next(o for o in h["walls"][0]["openings"] if o["kind"] == "entry")
    l = o["u"] - o["width"] / 2
    entry = box(l, 0, l + o["width"], 2)
    seen = set()
    for p in h["parts"]:
        if (
            p["wall"] != 0
            or min(p["z"] + p["depth"], h["decks"][0]["projection"]) - max(0, p["z"]) <= E
        ):
            continue
        data = p.get("id", 0)
        if 59 <= data <= 73:
            continue
        g = Polygon(p["points"])
        if (
            g.bounds[1] >= 2
            or g.bounds[3] <= 0
            or g.bounds[2] <= l
            or g.bounds[0] >= l + o["width"]
        ):
            continue
        if g.intersection(entry).area > E:
            seen.add(data)
            examples.setdefault(data, (key, p["key"]))
            if 98 <= data <= 100:
                heights.add(g.bounds[3])
    count.update(seen)
    if key == "1/1":
        for name in ["missing", "posts", "rise", "access", "profile", "outside", "storey"]:
            t = deepcopy(h)
            if name == "missing":
                t["roof"].pop(0)
            if name == "posts":
                t["platforms"][0]["center"][1] += 0.001
            if name == "rise":
                t["platforms"][-1]["center"][1] += 0.001
            if name == "access":
                t["walls"][0]["openings"][1]["b"] += 0.001
            if name == "profile":
                t["walls"][0]["top"][0][1] += 0.001
            if name == "outside":
                t["walls"][0]["openings"][0]["b"] = -0.001
            if name == "storey":
                t["storeys"][0]["pts"][0][0] += 0.001
            assert name in audit(t)["err"], name
        print("mutations OK")
print(count, heights, examples, remains, max(sizes, default=None))
```

</details>

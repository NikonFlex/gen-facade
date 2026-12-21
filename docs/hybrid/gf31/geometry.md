# Геометрический контроль отбора · gf#853

[проверено] 21.12.2026, Node 22.23.3. Исходная [подборка 3.0](../../../tools/hybrid/fresh/collections30/selection.ndjson) из 120 проектов и каталог 2.4. Это отобранные примеры, по ним нельзя оценить долю допустимых среди случайных предложений.

## Результаты аудита

[проверено] При повторной сборке всех 120 проектов [проверка 3.1](../../../tools/hybrid/fresh/synth/check31.mjs) приняла 120 разных объёмов. В записях стен 1 385 окон из 1 548 проёмов. Во входах нет полных фиксаций `fixed`, два проекта содержат частичные `keep`. Для контроля мы закрепили на всех стенах массивы проёмов, которые вернул генератор, очистили `keep` и повторили генерацию.

| Контроль | Наблюдение |
|---|---|
| Контуры этажей, ориентированные стены и массивы проёмов | Совпали без округления у всех 120 |
| Дополнительные вырезы фасада | В h2-2 потеряны три выреза №30. При равенстве номинальных окон из 120 приняты 119 |
| Применённые ID и SVG | При фиксации состав ID изменился у 31 дома, SVG изменился у 31 дома |
| Сдвиг первого окна на 1 мм вдоль стены | Генератор отклонил 2 подмены, сравнение с исходником исключило остальные 118 |
| Примыкания крыльев | 35 из 35 согласованы, у 11 односкатных отмечен сток [по методу 2.7](../../../tools/hybrid/fresh/synth/study27.mjs) |
| Дополнительные площадки | 9 на первом этаже с четырьмя контактами, у 6 на втором этаже опирание не определено |
| Наружный водосток | Все 442 выпуска у 111 домов совпали по стене и координате с сохранённым `details.json` 3.0 |
| Журнал оформления | У 117 домов пропущен хотя бы один ID. У 82 домов один и тот же ID применён и пропущен из-за пересечения в разных местах |

[проверено] Отдельный контроль для h8-1. При закреплении каждого поля `input` и предложении только семи садов от 0 до 6 [подбор 2.10](../../../tools/hybrid/fresh/synth/variants210.mjs) возвращает пять вариантов 0–4 с одинаковым домом. Это соответствует его назначению сравнивать дом вместе с участком.

## Границы проверки

[проверено] Проверка применяется после [generate](../../../tools/hybrid/fresh/synth/core.mjs). Сам генератор проверяет валидность контура, зазоры, перекрытия и обязательные детали. Затем check31 проверяет конечность чисел в геометрии, вход, наличие окон, стыки крыльев, контакты стоек дополнительных площадок первого этажа и лист SVG на отсутствие NaN, Infinity и undefined. При заданном образце проверяются все контуры и стены, тип и положение каждого проёма, габариты, число створок, признак второго света и полигоны вырезов, которые [заменяют номинальные окна](../../../tools/hybrid/fresh/synth/scene.mjs). Порядок обхода стен и проёмов сохраняется. Площадки, оформление и участок не входят в сравнение плана.

[проверено] Ключ различия объёмов содержит контуры и ориентированные стены, высоту этажа, плоскости крыши и кровель крыльев, треугольники сложной кровли при наличии и верхние границы стен. Это точное совпадение координат. Близкие размеры, поворот и зеркальное отражение могут дать разные ключи. Ключ не измеряет визуальное сходство. Отдельные пропуски на одной стене не отменяют применение детали на другой. [Узел водостока](../../../tools/hybrid/fresh/synth/outlets31.mjs) учитывается при совпадении низкой кромки, желоба, воронки, трубы, крепежа и выпуска по протоколу 3.0. Отсутствие подтверждённого выпуска даёт ноль.

[не проверено] Прочность, гидравлика, полный отвод воды со всей площади кровли, отсутствие любых коллизий в 3D, топология произвольного SVG и перенос на реальные планы GenPlan. Условие наличия входа и окон принято для исследовательской витрины частных домов.

## Локальный повтор

[проверено] В корне выполнить `node --test tests/check31.test.mjs`. При подмене проверок в памяти упали все 8 тестов, без подмены прошли 8. Для повтора замеров задать GF24 как в [инструкции 3.0](../gf30/README.md).

```sh
node --input-type=module <<'JS'
import {readFileSync} from 'node:fs';
import {generate,sheet} from './tools/hybrid/fresh/synth/core.mjs';
import {check31} from './tools/hybrid/fresh/synth/check31.mjs';
import {inspect27} from './tools/hybrid/fresh/synth/study27.mjs';
const lib=JSON.parse(readFileSync(process.env.GF24+'/catalog.json'));
const rows=readFileSync('tools/hybrid/fresh/collections30/selection.ndjson','utf8').trim().split('\n');
const stats={},volumes=new Set(),add=(k,n=1)=>stats[k]=(stats[k]??0)+n;
const ids=h=>[...new Set((h.decor?.log??[]).filter(r=>r.status==='applied').map(r=>r.id))].sort().join();
for(const line of rows){
 const {id,project:{input}}=JSON.parse(line);
 const h=generate(lib,input),a=check31(h),{joints,supports}=inspect27(h);
 volumes.add(a.signature);
 for(const key of ['windows','openings','outlets'])add(key,a[key]);
 if(a.outlets)add('drained');
 add('joints',joints.length);
 add('shedDrain',joints.filter(j=>j.drained).length);
 for(const s of supports)add('floor'+h.decks[s.deck].floor+'_'+s.status);
 if(a.skipped.length)add('someSkipped');
 if(h.decor?.log.some(r=>r.status==='skip'&&r.reason.includes('Пересечение')&&a.applied.includes(r.id)))
  add('partialConflict');
 const fixed=structuredClone(h.walls.map(w=>w.openings));
 const freeze=()=>generate(lib,{...input,keep:[],fixed});
 const copy=freeze();
 if(JSON.stringify(fixed)!==JSON.stringify(copy.walls.map(w=>w.openings)))throw Error(id);
 if(ids(h)!==ids(copy))add('changedIDs');
 if(sheet(h)!==sheet(copy))add('changedSVG');
 try{check31(copy,h);add('unchangedGeometry')}catch(e){console.log(id,e.message)}
 fixed.flat().find(o=>o.kind==='window').u+=.001;
 let shifted;
 try{shifted=freeze()}catch{add('rejectedByGenerator');continue}
 try{check31(shifted,h);throw Error(id)}catch(e){
  if(!e.message.includes('проёмы'))throw e;
  add('rejectedByCheck');
 }
}
console.log(rows.length,volumes.size,stats);
JS
```

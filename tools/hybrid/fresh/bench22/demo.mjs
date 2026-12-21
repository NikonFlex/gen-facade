import {readFileSync,writeFileSync} from 'node:fs';
import {generate,elevation21} from '../synth/core.mjs';
import {align} from '../roof-measure.mjs';
import {inputFor,pick,score} from './bench.mjs';
import assert from 'node:assert/strict';

const [catalog,part0,summary,out]=process.argv.slice(2);
const lib=JSON.parse(readFileSync(catalog));
const rows=readFileSync(part0,'utf8').trim().split('\n').slice(0,22).map(s=>JSON.parse(s));
const {free,fixed}=JSON.parse(readFileSync(summary));
function pct(f){return (100*f).toFixed(1).replace('.',',')+'%'}
function pair(i,locked){
 const batch=rows[2*i+locked].batch;
 const choices=[0,pick(batch,score)];
 assert.deepEqual(choices,[0,locked?3:1]);
 const inputs=choices.map(j=>inputFor(i,locked,j));
 const houses=inputs.map(o=>generate(lib,o));
 const views=align(houses.map(h=>elevation21(h,h.walls[0])));
 return '<div class="grid">'+views.map((view,k)=>{
  const row=batch[choices[k]];
  const title=k?'По трём критериям':'Первый вариант';
  const picture=Buffer.from(view).toString('base64');
  const studio='../index.html#input='+encodeURIComponent(JSON.stringify(inputs[k]));
  return '<article><div><b>'+title+'</b> <a href="'+studio+'">В студию ↗</a></div>'+
   '<img src="data:image/svg+xml;base64,'+picture+'" alt="Входная стена. '+title+'">'+
   '<p>По вертикали совпало осей — '+pct(row.vertical)+'. Регулярных троек — '+pct(row.regular)+'.</p>'+
   '<small>Весь дом · окон '+row.windows+' · применены номера '+(row.ids.join(', ')||'—')+'</small></article>';
 }).join('')+'</div>';
}
function table(group){
 return '<table><tr><th>Правило</th><th>Оси</th><th>Шаг</th><th>Детали</th><th>Окон</th></tr>'+
  [['Первый',group.first],['Только детали',group.coverage],['Все три',group.joint],['Сетка¹',group.variants[1]]].map(([label,t])=>
   '<tr><td>'+label+'</td><td>'+pct(t.vertical/t.n)+'</td><td>'+pct(t.regular/t.n)+'</td><td>'+pct(t.coverage/t.n)+'</td><td>'+(t.windows/t.n).toFixed(1).replace('.',',')+'</td></tr>').join('')+'</table>';
}
writeFileSync(out,`<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GenFacade · Цена регулярной сетки</title>
<style>
*{box-sizing:border-box}body{max-width:1180px;padding:24px;margin:auto;background:#f6f4ea;color:#213b35;font:16px/1.5 system-ui}
a{color:#176255}nav,article div{display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap}
nav{border-bottom:1px solid #bec6ba;font-size:14px;padding-bottom:15px}h1,h2{font:normal clamp(38px,5vw,60px)/1.12 Georgia,serif;margin:26px 0 8px}h2{font-size:30px}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
article{border:1px solid #d6dacd;background:#fffefa;padding:16px;border-radius:10px}
img{display:block;width:100%;height:clamp(225px,28vw,370px);margin-top:10px;background:#f4f6f0}
small{font-size:14px;color:#526960}p{margin:8px 0 14px}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th,td{text-align:right;border-bottom:1px solid #d6dacd;padding:6px 2px}th:first-child,td:first-child{text-align:left}
@media(max-width:750px){body{padding:14px}.grid{grid-template-columns:1fr}table{font-size:13px}article{padding:12px}}
</style>
<nav><b>GENFACADE　/　ЭКСПЕРИМЕНТ</b><a href="../lab/">Менять критерии выбора ↗</a><a href="../report/">К обзору ↗</a></nav>
<h1>Цена регулярной сетки</h1>
<p>На каждом плане генератор предложил пять домов. Мы сравнили первый вариант с тем, где лучше совпадают оси этажей, чаще повторяется шаг и помещается больше выбранных деталей. Вес у трёх критериев одинаковый.</p>
<h2>Когда окна выбирает генератор</h2>
<p>Профиль 11 · Русская усадьба · 9,8 × 7 м. Вторая раскладка выровняла окна, но треугольные сандрики над ними не поместились. Журнал фиксирует конфликт с карнизом на всех четырёх стенах. Одновременно изменился тип обрамления.</p>
${pair(10,0)}
<h2>Когда проёмы закреплены</h2>
<p>Профиль 2 · Хай-тек · 9,08 × 7 м. Среднее окно наверху специально сдвинуто на 10 см. Выбор сохраняет сдвиг. На плоской крыше добавляется зенитный фонарь. Его можно рассмотреть в студии.</p>
${pair(1,1)}
<h2>100 000 попыток</h2>
<p>10 000 прямоугольных планов × 2 режима × 5 вариантов. Средние значения по принятым домам в каждом режиме. «Оси» и «Шаг» измерены на входной стене. «Детали» показывают долю применённых номеров на всём доме. Число окон в отбор не входит.</p>
<div class="grid"><article><b>Свободные окна</b>${table(free)}</article><article><b>Закреплённые проёмы</b>${table(fixed)}</article></div>
<p><small>¹ Для контроля после опыта взяли второй вариант, двускатную крышу с обрамлением board и раскладкой legacy. При закреплении проёмов раскладка отключена.</small></p>
<p>Для расчёта учитываем совпадение верхней оси с любой нижней, в том числе осью двери. Для ритма считаем тройки с двумя равными шагами на одном этаже. Допуск 1 мм. Запрос на регулярность условный. Сравнение не измеряет красоту, освещённость и историческую достоверность.</p>
<p><a href="https://doi.org/10.3390/arts14010018">Arlet · регулярность осей в Западном Поморье</a> · <a href="https://environment.uwe.ac.uk/conweb/house_ages/flypast/print.htm">UWE · окна и простенки в Англии</a></p>
</html>`);

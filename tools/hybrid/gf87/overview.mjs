import {readFileSync,writeFileSync} from 'node:fs';
import {isDeepStrictEqual as same} from 'node:util';
import assert from 'node:assert/strict';
import {collect,read,root} from './report.mjs';
import {better} from './select.mjs';
import {applyPatch} from '../gf8/gallery/patch.mjs';
const {data,summary}=await collect();
const {lib}=await import('../gf84/run.mjs');
const {generate,elevation21}=await import('../fresh/synth/core.mjs');
const {houses}=read('../gf86/web/data');
const f=x=>x.toFixed(2).replace('.',',');
const escape=x=>x.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const improvements=data.filter(x=>x.best.a>x.start.a).sort((a,b)=>b.best.a-b.start.a-(a.best.a-a.start.a));
const photo=(type,buf,label)=>`<figure><figcaption>${label}</figcaption><img alt="${label}" src="data:image/${type};base64,${buf.toString('base64')}"></figure>`;
function changed(x,i){
 const {start,best,house}=x;
 const initial=houses[house].groups[2][0].signals.living;
 assert.ok(best.signals.living>=initial*1.05-1e-6);
 const repairs=best.rules.filter((r,i)=>r.pass!==start.rules[i].pass).map(r=>r.label);
 const views=[start,best].map(t=>generate(lib,applyPatch(houses[house].project,t.patch).input));
 const walls=views[0].walls.filter((w,k)=>!same(w.openings,views[1].walls[k].openings));
 assert.ok(walls.length);
 const drawings=walls.map(w=>`<p>Стена ${w.index+1}</p><div class="pair">${views.map((h,k)=>
  photo('svg+xml',Buffer.from(elevation21(h,h.walls[w.index])),k?'После':'До')).join('')}</div>`).join('');
 return `<article ${i?'hidden':''}><small>${house} · ${x.id}</small><h3>${escape(x.text)}</h3>
 <b>S ${f(start.s)} → ${f(best.s)}　 A ${f(start.a)} → ${f(best.a)}</b>
 <p>Исправлено · ${repairs.join(' · ')}</p>
 <p>Исходный дом · ${f(initial)} лк　Цель · ${f(initial*1.05)} лк<br>До и после коррекции · ${f(start.signals.living)} → ${f(best.signals.living)} лк</p>
 ${drawings}<p>Остались замечания · ${best.rules.filter(r=>r.pass===false).map(r=>r.label).join(' · ')||'нет'}</p></article>`;
}
const rows=read('dataset/predictions').filter(x=>x.split==='test');
const flags=[];
const photos=Object.entries(Object.groupBy(rows,x=>x.house)).map(([id,trio],i)=>{
 const samples=houses[id.slice(4)].groups[1];
 const pair=trio.sort((a,b)=>a.index-b.index).map(x=>{
  const t=samples[x.index],repair=samples[1];
  assert.ok(t.ok&&repair.ok&&repair.facts.belt&&x.missing===!t.facts.belt);
  const allow=x.learned&&x.missing&&better(t,repair);
  const blockers=repair.rules.filter((r,i)=>r.pass===false&&t.rules[i].pass!==false).map(r=>r.label);
  flags.push({house:id,option:x.index,missing:x.missing,alarm:x.learned,allow,blockers:x.missing?blockers:[]});
  const label=({0:'Исходный дом',1:'Пояс сохранён',5:'Пояс удалён'})[x.index];
  return `<div>${photo('png',readFileSync(root+'dataset/'+x.image+'.png'),label)}
  <strong class="${x.learned===x.missing?'yes':'no'}">${x.learned?'Тревога':'Без тревоги'} · ${x.learned===x.missing?'верно':'ошибка'}</strong></div>`;
 }).join('');
 return `<article ${i?'hidden':''}><div class="trio">${pair}</div>
 <p>При возврате пояса появятся замечания · ${flags.at(-1).blockers.join(' · ')||'нет'}</p></article>`;
}).join('');
writeFileSync(root+'feedback.json',JSON.stringify(flags,null,2)+'\n');
const picker=(ids,label)=>`<select aria-label="${label}">${ids.map(x=>'<option>'+x+'</option>').join('')}</select>`;
const tab=[['start','GF8.6 с правкой оттенка'],['best','Исправления в пределах просьбы'],['optional','Если разрешить правки окон везде']].map(([key,title])=>{
 const x=summary.all[key];
 return `<tr><td>${title}</td><td>${f(x.s)}</td><td>${f(x.a)}</td><td>${x.improved}/90</td></tr>`;
}).join('');
const metrics=read('dataset/metrics').test;
const table=Object.entries({small:'SmolVLM 256M',large:'SmolVLM 500M',globalDiff:'Порог разности',learned:'Обученный детектор'}).map(([k,name])=>{
 const {tp,fp}=metrics.changed[k];
 return `<tr><td>${name}</td><td>${tp}/5</td><td>${fp}/5</td><td>${metrics.all[k].fp-fp}/5</td></tr>`;
}).join('');
const rescue=read('rescue').map(({id,job,trials,pick})=>{
 const x=data.find(t=>t.id===job&&t.house===id);
 const row=trials[pick];
 if(!row)return `<p>${id} · Ни один подъём не прошёл. Первая причина — ${escape(trials[0].reason)}.</p>`;
 const [a,b]=[x.best,row].map(t=>generate(lib,applyPatch(houses[id].project,t.patch).input));
 const w=b.walls.findIndex(w=>Math.max(...w.top.map(t=>t[1]))-Math.min(...w.top.map(t=>t[1]))>0.1);
 assert.ok(w>=0);
 return `<h3>${id} · ${escape(x.text)}</h3>
 <b>S ${f(x.best.s)} → ${f(row.s)}　 A ${f(x.best.a)} → ${f(row.a)}</b>
 <p>Подъём ${f(row.rise)} м даёт угол ${f(row.rules[10].readings[0])}°. Сохранили оттенок входа и пояс. Появилась ещё одна применимая рекомендация. Угол прошёл проверку, прежние замечания остались.</p>
 <div class="pair">${[a,b].map((h,k)=>photo('svg+xml',Buffer.from(elevation21(h,h.walls[w])),k?'После · стена '+(w+1):'До · стена '+(w+1))).join('')}</div>`;
}).join('');
const html=`<!doctype html><html lang="ru"><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Что удалось исправить · GF8.7</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;background:#eef2ec;color:#162f32;font:16px/1.5 system-ui,sans-serif;max-width:980px;padding:4vw 14px}
header,section{padding:clamp(16px,4vw,36px);border-radius:16px;margin-bottom:16px;background:white}
header{background:#123d3c;color:#fff}header p{color:#d8e6e2}small{font-weight:bold;letter-spacing:1.5px}
h1,h2,h3{line-height:1.18;margin:.4em 0 .8em}h1{font-size:clamp(30px,5vw,46px)}p{color:#445b5c;margin:.6em 0}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{font-size:15px;text-align:right;padding:10px 6px;border-bottom:1px solid #dfe7df}th:first-child,td:first-child{text-align:left}
tbody tr:nth-child(2){background:#e8f4eb}select{font:inherit;font-weight:bold;color:#124c44;padding:6px;border:1px solid #69998a;background:white;border-radius:6px;max-width:100%}
article{margin-top:16px}.pair,.trio{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.trio{grid-template-columns:repeat(3,minmax(0,1fr));text-align:center}
figure{margin:0;border:1px solid #dee5df;border-radius:8px;overflow:hidden}figcaption{text-align:center;background:#f2f5ef;padding:5px}
img{display:block;width:100%;height:auto}.yes,b{color:#006452}.no{color:#ac4524}
@media(max-width:580px){body{font-size:14px;padding:8px}.pair,.trio{grid-template-columns:1fr}td,th{font-size:12px;padding:8px 2px;overflow-wrap:anywhere}.trio img{max-width:224px;margin:auto}}
</style>
<header><small>ИТМО　/　GF8.7　/　30 ДОМОВ　/　90 ПРОСЬБ</small>
<h1>Что удалось исправить<br>без потери баллов за просьбу</h1>
<p>Программа улучшила ${improvements.length} вариантов из 90. Все они относятся к просьбе добавить света и разбить японский сад. Оба пункта просьбы проверялись отдельно.</p></header>
<section><h2>Сколько даёт свобода менять окна</h2>
<table><thead><tr><th>Вариант</th><th>S</th><th>A</th><th>A вырос</th></tr></thead><tbody>${tab}</tbody></table>
<p>S показывает выполнение просьбы, A — долю выполненных рекомендаций из применимых. Шкала от 0 до 100. Цель по обеим оценкам — 90.</p>
<p>При исходных ограничениях A не превысит ${f(summary.bound.upper)} даже в оптимистичном расчёте. В ${summary.all.best.lowerLiving} из ${improvements.length} исправленных проектов свет снизился, оставшись выше цели. Последняя строка — отдельный опыт на копиях домов. В нём окна можно менять даже при просьбе о крыше или цвете.</p></section>
<section><h2>Окна до и после коррекции</h2>${picker(improvements.map(x=>x.house+' · A '+f(x.start.a)+' → '+f(x.best.a)),'Выберите дом')}
${improvements.map(changed).join('')}</section>
<section id="pitch"><small>ДОПОЛНИТЕЛЬНО · ВНЕ ОСНОВНОЙ ТАБЛИЦЫ</small><h2>Если подобрать высоту ската</h2>${rescue}</section>
<section><h2>Видит ли модель пропажу отделки</h2>
<p>На пяти домах проверены три пары на дом. Правильная тревога нужна только при исчезновении пояса. Последние два столбца показывают ложные тревоги.</p>
<table><thead><tr><th>Проверка</th><th>Потеря</th><th>Сохранён</th><th>Копия</th></tr></thead><tbody>${table}</tbody></table>
<p>Выберите дом, чтобы увидеть вердикты обученного детектора. В первом столбце исходник сравнивается с собственной копией. После верных тревог проверили возврат отделки. Проверку без новых замечаний прошли ${flags.filter(x=>x.allow).length} из ${flags.filter(x=>x.missing&&x.alarm).length} вариантов.</p>
${picker([...new Set(rows.map(r=>r.house))],'Дом для проверки пояса')}${photos}</section>
<footer>Синтетические примеры. Использованы виды из генератора. Оценки отражают заданные правила и не подтверждают готовность к строительству.</footer>
<script>for(const menu of document.querySelectorAll('select'))menu.onchange=()=>menu.parentElement.querySelectorAll('article').forEach((a,i)=>a.hidden=menu.selectedIndex!==i)</script></html>`;
writeFileSync(root+'overview.html',html);

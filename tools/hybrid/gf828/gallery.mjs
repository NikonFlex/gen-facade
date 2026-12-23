import assert from 'node:assert/strict';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

function assertPct(val, label) {
  assert(
    typeof val === 'number' && Number.isFinite(val) && val >= 0 && val <= 100,
    `Некорректное значение ${label} вне 0..100`
  );
}

function validateSide(side, label) {
  assert(side && typeof side === 'object', `Нет блока ${label}`);
  assert(typeof side.cm === 'number' && Number.isFinite(side.cm) && side.cm >= 0, `Некорректное cm в ${label}`);
  assertPct(side.a, `${label}.a`);
  assert(Number.isInteger(side.extra) && side.extra >= 0, `Некорректное extra в ${label}`);
  assert(typeof side.repair === 'string', `Поле repair в ${label} должно быть строкой`);
}

function validateChanges(list, label) {
  assert(Array.isArray(list), `Нет массива ${label}`);
  for (const ch of list) {
    assert(Number.isInteger(ch.opening) && ch.opening >= 1, `Неверный номер окна в ${label}`);
    assert(typeof ch.living === 'boolean', `Неверный флаг living в ${label}`);
    assert(typeof ch.from === 'number' && Number.isFinite(ch.from) && ch.from > 0, `Неверное from в ${label}`);
    assert(typeof ch.to === 'number' && Number.isFinite(ch.to) && ch.to > 0, `Неверное to в ${label}`);
    assert(typeof ch.shift === 'number' && Number.isFinite(ch.shift), `Неверное shift в ${label}`);
  }
}

export function isSameVariant(c) {
  return (
    c.minimal.cm === c.quality.cm &&
    c.minimal.extra === c.quality.extra &&
    Math.abs(c.minimal.a - c.quality.a) < 1e-6 &&
    c.minimal.repair === c.quality.repair &&
    c.walls.every((w) => w.minimal === w.quality)
  );
}

export function pickWall(c) {
  const diff = c.walls.find((w) => w.minimal !== w.quality);
  if (diff) return diff.wall;
  const changed = c.walls.find((w) => w.minimal !== w.old || w.quality !== w.old);
  return changed ? changed.wall : c.walls[0].wall;
}

function verify({ cases }) {
  assert(Array.isArray(cases) && cases.length > 0, 'Нет домов');
  const ids = new Set();
  for (const c of cases) {
    assert(typeof c.id === 'string' && c.id.length > 0 && !ids.has(c.id), `Неверный или повторный дом ${c.id}`);
    ids.add(c.id);
    assert(typeof c.oldCm === 'number' && Number.isFinite(c.oldCm) && c.oldCm >= 0, `Некорректное oldCm у ${c.id}`);
    assertPct(c.baseA, `${c.id}.baseA`);
    assert(Array.isArray(c.issues) && c.issues.every((x) => typeof x === 'string'), `Неверный issues у ${c.id}`);
    validateSide(c.minimal, `${c.id}.minimal`);
    validateSide(c.quality, `${c.id}.quality`);
    assert(Array.isArray(c.walls) && c.walls.length > 0, `Нет стен у ${c.id}`);
    const wallNums = new Set();
    for (const w of c.walls) {
      assert(Number.isInteger(w.wall) && w.wall >= 1 && !wallNums.has(w.wall), `Неверный номер стены ${w.wall}`);
      wallNums.add(w.wall);
      for (const k of ['old', 'minimal', 'quality']) {
        assert(typeof w[k] === 'string' && w[k].length > 0, `Нет PNG ${k} на стене ${w.wall}`);
      }
      assert(w.changes && typeof w.changes === 'object', `Нет changes на стене ${w.wall}`);
      validateChanges(w.changes.minimal, `${c.id}.w${w.wall}.minimal`);
      validateChanges(w.changes.quality, `${c.id}.w${w.wall}.quality`);
    }
  }
}

export function prepare(data) {
  verify(data);
  const { cases } = data;
  const all = cases.map((_, i) => i);
  const diffExtra = all.filter((i) => cases[i].minimal.extra !== cases[i].quality.extra);
  const diffAny = all.filter((i) => !isSameVariant(cases[i]));
  const gainCm = all.filter(
    (i) => cases[i].minimal.cm > cases[i].oldCm || cases[i].quality.cm > cases[i].oldCm
  );
  const single = all.filter((i) => isSameVariant(cases[i]) && cases[i].minimal.cm > 0);
  const refusal = all.filter((i) => cases[i].minimal.cm === 0 && cases[i].quality.cm === 0);

  const isNew = (i) => cases[i].id.startsWith('631-');
  const initial =
    diffExtra.find(isNew) ??
    diffExtra[0] ??
    diffAny.find(isNew) ??
    diffAny[0] ??
    gainCm[0] ??
    0;

  const mean = (fn) => cases.reduce((acc, c) => acc + fn(c), 0) / cases.length;
  const summary = {
    total: cases.length,
    diffExtra: diffExtra.length,
    diffAny: diffAny.length,
    gainCm: gainCm.length,
    single: single.length,
    refusal: refusal.length,
    minMeanA: mean((c) => c.minimal.a),
    minMeanExtra: mean((c) => c.minimal.extra),
    qualMeanA: mean((c) => c.quality.a),
    qualMeanExtra: mean((c) => c.quality.extra),
  };

  return {
    cases,
    initial,
    summary,
    filters: {
      all,
      diff_extra: diffExtra,
      diff_any: diffAny,
      gain_cm: gainCm,
      single,
      refusal,
    },
  };
}

const PAGE_TEMPLATE = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Как расширить окна гостиных · GF8.28</title>
<style>
:root{
 --paper:#f6f5f0; --ink:#142e36; --muted:#485e64; --rule:#ced9d6;
 --green:#096855; --mint:#e1f1ea; --orange:#944717; --sand:#fff1df;
}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;color:var(--ink);background:var(--paper);font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1240px,96%);margin:auto;padding:16px 0 32px}
h1,h2{font:normal clamp(25px,3.6vw,40px)/1.12 Georgia,serif;letter-spacing:-.02em;margin:14px 0 6px}
h2{font-size:21px;margin-top:8px}
p{margin:6px 0 11px}
a{color:inherit;text-underline-offset:3px}
header,figcaption,.values,nav,#walls,.pair,section{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{border-bottom:1px solid var(--rule);padding:0 0 10px;font-size:14px;color:var(--green)}
header strong{letter-spacing:.08em}
header span{flex:auto}
.small,footer,label,th{color:var(--muted);font-size:13.5px}
nav{margin:14px 0;align-items:flex-end;flex-wrap:wrap}
label{flex:1;min-width:170px}
select,button{font:500 14.5px system-ui;color:var(--ink);border-radius:8px;padding:8px 12px;cursor:pointer}
select{display:block;width:100%;margin-top:4px;background:white;border:1px solid #aebfb9}
button{color:inherit;background:none;border:none}
select:hover,button:hover{box-shadow:inset 0 0 0 1px var(--green)}
:focus-visible{outline:2px solid var(--orange);outline-offset:2px}
#walls{border-radius:10px;padding:3px;gap:3px;background:#e4eae6;flex-wrap:wrap}
#walls [aria-pressed=true]{background:var(--green);color:white}
#walls .changed::after{content:' •';color:var(--orange)}
#walls [aria-pressed=true].changed::after{color:#ffd8a8}
.meta{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin:0 0 10px;font-size:14px}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12.5px;font-weight:600;white-space:nowrap}
.b-ok{background:var(--mint);color:var(--green)}
.b-warn{background:var(--sand);color:var(--orange)}
.b-base{background:#e6ecea;color:var(--ink)}
.b-refusal{background:#f8e2e2;color:#8e1e24}
.pair,section{align-items:stretch}
figure,article{flex:1;min-width:0;margin:0}
figure{background:white;border:1px solid var(--rule);border-radius:12px;overflow:hidden;display:flex;flex-direction:column}
figcaption{background:#e8ede9;padding:8px 12px;font-weight:600;font-size:14px}
figure.is-ok{border-color:var(--green)}
figure.is-ok figcaption{color:var(--green);background:var(--mint)}
figure.is-refusal{border-color:#d99a9d}
figure.is-refusal figcaption{color:#8e1e24;background:#f8e2e2}
img{display:block;width:100%;height:clamp(180px,19vw,245px);object-fit:contain;background:white}
.values{border-top:1px solid var(--rule);padding:8px 12px;gap:8px;font-size:13.5px;flex-wrap:wrap;margin-top:auto}
.note-line{padding:0 12px 9px;font-size:13px;color:var(--muted)}
#issues{padding:9px 14px;background:var(--sand);color:var(--orange);border-left:3px solid;margin:12px 0;font-size:14px}
ul{margin:4px 0;padding-left:20px}
section{margin:14px 0 18px;border-top:1px solid var(--rule);padding-top:10px;gap:20px}
table{width:100%;background:white;border-collapse:collapse;font-size:13.5px}
td,th{padding:7px 8px;border-bottom:1px solid var(--rule);text-align:right}
th{text-align:left;font-weight:500}
thead th{background:#e9ede9;text-align:right}
thead th:first-child,tbody td:first-child{text-align:left}
.changes-tbl td:nth-child(3),.changes-tbl td:nth-child(4){white-space:nowrap}
.changes-tbl tbody tr.wall-row{cursor:pointer}
.changes-tbl tbody tr.wall-row:hover{background:#f0f5f2}
.changes-tbl tbody tr.is-active{background:var(--mint);box-shadow:inset 3px 0 0 var(--green)}
.tag-req{color:var(--green);font-weight:600}
.tag-coord{color:var(--orange);font-weight:600}
footer{padding-top:12px;border-top:1px solid var(--rule)}
@media(max-width:960px){
 .pair,section{flex-direction:column}
 main{max-width:640px}
 header span{display:none}
 img{height:auto;max-height:255px}
 th,td{padding:6px 5px;overflow-wrap:anywhere}
 .changes-tbl td:nth-child(3),.changes-tbl td:nth-child(4){white-space:normal}
 table{table-layout:fixed}
}
</style>
</head>
<body>
<main>
<header><strong>ИТМО / GF8.28</strong><span>Сравнение альтернатив — минимум правок и максимум по A</span><a id="link">#дом/стена</a></header>
<h1>Как расширить окна гостиных</h1>
<p>Просьба — расширить все окна гостиных на 10 см. Если это невозможно, проверяем прибавку 5 см. При одинаковой прибавке сравниваем два варианта. Первый затрагивает меньше окон других комнат. Второй даёт наибольшую оценку A — это доля выполненных применимых рекомендаций.</p>

<nav aria-label="Выбор подборки, дома и стены">
<label>Подборка<select id="filter"></select></label>
<label>Дом<select id="house"></select></label>
<div id="walls" role="group" aria-label="Стена фасада"></div>
</nav>

<div class="meta" id="caseMeta"></div>

<div class="pair">
<figure id="oldCard">
 <figcaption><span>Исходный дом</span><span class="badge b-base">База</span></figcaption>
 <img alt="">
 <div class="values"><span>Правила A <b id="oldA"></b></span><span id="oldCm" class="small"></span></div>
</figure>
<figure id="minCard">
 <figcaption><span>Минимум правок</span><b id="minBadge"></b></figcaption>
 <img alt="">
 <div class="values"><span>Правила A <b id="minA"></b></span><span>Вне гостиных <b id="minExtra"></b></span></div>
 <div class="note-line" id="minRepair"></div>
</figure>
<figure id="qualCard">
 <figcaption><span>Максимум по A</span><b id="qualBadge"></b></figcaption>
 <img alt="">
 <div class="values"><span>Правила A <b id="qualA"></b></span><span>Вне гостиных <b id="qualExtra"></b></span></div>
 <div class="note-line" id="qualRepair"></div>
</figure>
</div>

<aside id="issues" hidden><strong>Разбор результата</strong><ul></ul></aside>

<section>
<article>
<h2>Изменённые окна — минимум правок</h2>
<table class="changes-tbl" id="minChanges" aria-label="Изменённые окна варианта минимум правок">
<thead><tr><th>Стена и окно</th><th>Тип</th><th>Ширина</th><th>Сдвиг оси</th></tr></thead>
<tbody></tbody>
</table>
</article>

<article>
<h2>Изменённые окна — максимум по A</h2>
<table class="changes-tbl" id="qualChanges" aria-label="Изменённые окна варианта максимум качества">
<thead><tr><th>Стена и окно</th><th>Тип</th><th>Ширина</th><th>Сдвиг оси</th></tr></thead>
<tbody></tbody>
</table>
</article>
</section>

<section>
<article>
<h2>Сводка по всем домам</h2>
<p class="small" id="summaryNote"></p>
<table id="summary" aria-label="Сводка по серии">
<thead><tr><th>Вариант</th><th>Средний A</th><th>Других окон в среднем</th></tr></thead>
<tbody></tbody>
</table>
</article>
</section>

<footer>Синтетические дома. Исследовательский эксперимент GF8.28. A — доля выполненных применимых рекомендаций. Проверки не инженерные, строительные нормы не проверялись.</footer>
</main>
<script id="payload" type="application/json">/*PAYLOAD*/</script>
<script>
'use strict';
const {cases,initial,summary,filters}=JSON.parse(document.getElementById('payload').textContent);
const get=id=>document.getElementById(id);
const filterEl=get('filter'),houseEl=get('house'),wallsEl=get('walls'),linkEl=get('link');
const filterLabels={
 all:'Все дома',
 diff_extra:'Разное число правок',
 diff_any:'Есть две альтернативы',
 gain_cm:'Улучшения с GF8.27',
 single:'Один вариант',
 refusal:'Отказ',
};
const pct=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:1})+'%';
const num2=x=>x.toLocaleString('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2});
const route=(id,wall)=>'#'+encodeURIComponent(id)+'/'+wall;

let curIdx=initial;
let curWall=null;

function sameVariant(c){
 return c.minimal.cm===c.quality.cm&&c.minimal.extra===c.quality.extra&&
  Math.abs(c.minimal.a-c.quality.a)<1e-6&&c.minimal.repair===c.quality.repair&&
  c.walls.every(w=>w.minimal===w.quality);
}

function pickWall(c){
 const diff=c.walls.find(w=>w.minimal!==w.quality);
 if(diff)return diff.wall;
 const changed=c.walls.find(w=>w.minimal!==w.old||w.quality!==w.old);
 return changed?changed.wall:c.walls[0].wall;
}

function fmtShift(shiftMeters){
 const cm=Math.round(shiftMeters*1000)/10;
 if(Math.abs(cm)<0.05)return '0 см';
 const sign=cm>0?'+':'−';
 return sign+Math.abs(cm).toLocaleString('ru-RU',{maximumFractionDigits:1})+' см';
}

function populateFilters(){
 filterEl.replaceChildren();
 for(const [key,label] of Object.entries(filterLabels)){
  const o=document.createElement('option');
  o.value=key;
  o.textContent=\`\${label} (\${filters[key].length})\`;
  filterEl.append(o);
 }
}

function populateHouses(){
 const list=filters[filterEl.value]||filters.all;
 houseEl.replaceChildren();
 for(const i of list){
  const c=cases[i];
  const o=document.createElement('option');
  o.value=c.id;
  o.textContent=c.id+' · +'+c.minimal.cm+' см';
  houseEl.append(o);
 }
 if(!list.includes(curIdx)&&list.length>0){
  curIdx=list[0];
  curWall=pickWall(cases[curIdx]);
 }
 if(cases[curIdx])houseEl.value=cases[curIdx].id;
}

function renderSummary(){
 get('summaryNote').textContent=
  'Всего домов — '+summary.total+'. Два варианта — '+summary.diffAny+', один — '+summary.single+', без изменений — '+summary.refusal+'. Улучшений с GF8.27 — '+summary.gainCm+'.';
 const body=get('summary').querySelector('tbody');
 body.replaceChildren();
 for(const r of [
  ['Минимум правок',pct(summary.minMeanA),summary.minMeanExtra.toLocaleString('ru-RU',{maximumFractionDigits:2})],
  ['Максимум по A',pct(summary.qualMeanA),summary.qualMeanExtra.toLocaleString('ru-RU',{maximumFractionDigits:2})],
 ]){
  const tr=document.createElement('tr');
  r.forEach((v,idx)=>{
   const el=document.createElement(idx===0?'th':'td');
   el.textContent=v;tr.append(el);
  });
  body.append(tr);
 }
}

function renderChangesTable(tableId,c,key){
 const tbody=get(tableId).querySelector('tbody');
 tbody.replaceChildren();
 let count=0;
 for(const w of c.walls){
  for(const ch of w.changes[key]){
   count+=1;
   const tr=document.createElement('tr');
   tr.className=w.wall===curWall?'wall-row is-active':'wall-row';
   tr.onclick=()=>{curWall=w.wall;renderCase();};
   const td1=document.createElement('td');
   td1.textContent=\`Стена \${w.wall}, окно \${ch.opening}\`;
   const td2=document.createElement('td');
   td2.className=ch.living?'tag-req':'tag-coord';
   td2.textContent=ch.living?'Гостиная':'Вне гостиной';
   const td3=document.createElement('td');
   const dCm=Math.round((ch.to-ch.from)*100);
   td3.textContent=\`\${num2(ch.from)} → \${num2(ch.to)} м (\${dCm>=0?'+':''}\${dCm} см)\`;
   const td4=document.createElement('td');
   td4.textContent=fmtShift(ch.shift);
   tr.append(td1,td2,td3,td4);
   tbody.append(tr);
  }
 }
 if(count===0){
  const tr=document.createElement('tr');
  const td=document.createElement('td');
  td.colSpan=4;
  td.className='small';
  td.textContent='Окна не изменялись.';
  tr.append(td);
  tbody.append(tr);
 }
}

function fillVariant(cardId,badgeId,aId,extraId,repairId,v,imgB64,altText){
 const card=get(cardId);
 card.className=v.cm>0?'is-ok':'is-refusal';
 card.querySelector('img').src='data:image/png;base64,'+imgB64;
 card.querySelector('img').alt=altText;
 get(badgeId).textContent=v.cm>0?\`+\${v.cm} см\`:'Отказ';
 get(aId).textContent=pct(v.a);
 get(extraId).textContent=String(v.extra);
 get(repairId).textContent=v.cm>0?(v.repair||'Обычный монтаж'):'Откат к исходному дому';
}

function renderCase(){
 const c=cases[curIdx];
 if(!c)return;
 const single=sameVariant(c);
 get('qualCard').hidden=single;
 get('qualChanges').closest('article').hidden=single;
 get('minCard').querySelector('figcaption span').textContent=single?'Результат':'Минимум правок';
 get('minChanges').closest('article').querySelector('h2').textContent=single?'Изменённые окна':'Изменённые окна — минимум правок';
 const wallObj=c.walls.find(w=>w.wall===curWall)||c.walls[0];
 curWall=wallObj.wall;

 const h=route(c.id,curWall);
 if(location.hash!==h)history.replaceState(null,'',h);
 linkEl.href=h;linkEl.textContent=h;

 wallsEl.replaceChildren();
 for(const w of c.walls){
  const btn=document.createElement('button');
  btn.type='button';
  btn.value=String(w.wall);
  btn.setAttribute('aria-pressed',String(w.wall===curWall));
  if(single?w.minimal!==w.old:w.minimal!==w.quality)btn.className='changed';
  btn.textContent=\`Стена \${w.wall}\`;
  btn.onclick=()=>{curWall=w.wall;renderCase();};
  wallsEl.append(btn);
 }

 const meta=get('caseMeta');
 meta.replaceChildren();
 const badge=document.createElement('span');
 if(c.minimal.cm===0&&c.quality.cm===0){
  badge.className='badge b-refusal';
  badge.textContent='Отказ';
 }else if(sameVariant(c)){
  badge.className='badge b-base';
  badge.textContent='Один вариант';
 }else{
  badge.className='badge b-ok';
  badge.textContent='Две альтернативы';
 }
 const info=document.createElement('span');
 info.className='small';
 info.textContent='Дом '+c.id+' · стена '+curWall+' · в GF8.27 +'+c.oldCm+' см · сейчас +'+c.minimal.cm+' см';
 meta.append(badge,info);

 const oldImg=get('oldCard').querySelector('img');
 oldImg.src='data:image/png;base64,'+wallObj.old;
 oldImg.alt=\`Исходный дом · \${c.id} · стена \${curWall}\`;
 get('oldA').textContent=pct(c.baseA);
 get('oldCm').textContent='До правок';

 fillVariant('minCard','minBadge','minA','minExtra','minRepair',c.minimal,wallObj.minimal,\`Минимум правок · \${c.id} · стена \${curWall}\`);
 fillVariant('qualCard','qualBadge','qualA','qualExtra','qualRepair',c.quality,wallObj.quality,\`Максимум качества · \${c.id} · стена \${curWall}\`);

 renderChangesTable('minChanges',c,'minimal');
 renderChangesTable('qualChanges',c,'quality');

 const issuesBox=get('issues');
 const ul=issuesBox.querySelector('ul');
 ul.replaceChildren();
 if(c.issues.length>0){
  issuesBox.hidden=false;
  for(const text of c.issues){
   const li=document.createElement('li');
   li.textContent=text;
   ul.append(li);
  }
 }else{
  issuesBox.hidden=true;
 }
}

function applyHash(){
 const raw=location.hash.replace(/^#/,'').trim();
 if(!raw)return false;
 const [rawId,rawWall]=raw.split('/');
 const id=decodeURIComponent(rawId||'');
 const idx=cases.findIndex(c=>c.id===id);
 if(idx<0)return false;
 curIdx=idx;
 const wNum=Number(rawWall);
 curWall=cases[idx].walls.some(w=>w.wall===wNum)?wNum:pickWall(cases[idx]);
 filterEl.value='all';
 populateHouses();
 renderCase();
 return true;
}

populateFilters();
renderSummary();
if(!applyHash()){
 curWall=pickWall(cases[curIdx]);
 populateHouses();
 renderCase();
}

filterEl.onchange=()=>{populateHouses();renderCase();};
houseEl.onchange=()=>{
 const idx=cases.findIndex(c=>c.id===houseEl.value);
 if(idx>=0){curIdx=idx;curWall=pickWall(cases[curIdx]);renderCase();}
};
window.addEventListener('hashchange',applyHash);
</script>
</body>
</html>
`;

export function build(data) {
  const payload = prepare(data);
  return PAGE_TEMPLATE.replace('/*PAYLOAD*/', () => JSON.stringify(payload).replaceAll('<', '\\u003c'));
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const root = 'outputs/gf828/';
  const tmp = `${root}index.${process.pid}.tmp`;
  const data = JSON.parse(readFileSync(`${root}gallery.json`, 'utf8'));
  writeFileSync(tmp, build(data), 'utf8');
  renameSync(tmp, `${root}index.html`);
}

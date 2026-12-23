import assert from 'node:assert/strict';
import { existsSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const METHOD_KEYS = ['feedback', 'rule', 'blind', 'static'];
const METHOD_LABELS = Object.freeze({
  feedback: 'MLP с причиной',
  rule: 'Правило с причиной',
  blind: 'MLP без причины',
  static: 'Второй по правилу',
});

function assertPct(val, label) {
  assert(
    typeof val === 'number' && Number.isFinite(val) && val >= 0 && val <= 100,
    `Некорректное значение ${label} вне 0..100`
  );
}

function validateAttempt(att, label) {
  if (att === null) return;
  assert(att && typeof att === 'object', `Неверный объект ${label}`);
  assert(Number.isInteger(att.index) && att.index >= -1, `Неверный index в ${label}`);
  assert(typeof att.ok === 'boolean', `Нет boolean ok в ${label}`);
  assert(Number.isInteger(att.extra) && att.extra >= 0, `Неверное extra в ${label}`);
  assert(typeof att.action === 'string', `Поле action в ${label} должно быть строкой`);
  assert(typeof att.reason === 'string', `Поле reason в ${label} должно быть строкой`);
  if (att.ok) {
    assertPct(att.a, `${label}.a`);
  } else {
    assert(att.a === null, `Поле a в ${label} должно быть null при отказе`);
  }
}

export function pickWall(c, method) {
  const diff = c.walls.find((w) => w[method] !== w.old);
  if (diff) return diff.wall;
  const any = c.walls.find((w) => METHOD_KEYS.some((m) => w[m] !== w.old));
  return any ? any.wall : c.walls[0].wall;
}

function verify({ cases }) {
  assert(Array.isArray(cases) && cases.length > 0, 'Нет домов');
  const ids = new Set();
  for (const c of cases) {
    assert(typeof c.id === 'string' && c.id.length > 0 && !ids.has(c.id), `Неверный или повторный дом ${c.id}`);
    ids.add(c.id);
    assertPct(c.baseA, `${c.id}.baseA`);
    assert(typeof c.possible === 'boolean', `Нет boolean possible у ${c.id}`);
    validateAttempt(c.first, `${c.id}.first`);
    assert(c.methods && typeof c.methods === 'object', `Нет methods у ${c.id}`);
    for (const m of METHOD_KEYS) {
      validateAttempt(c.methods[m], `${c.id}.methods.${m}`);
    }
    assert(Array.isArray(c.walls) && c.walls.length > 0, `Нет стен у ${c.id}`);
    const wallNums = new Set();
    for (const w of c.walls) {
      assert(Number.isInteger(w.wall) && w.wall >= 1 && !wallNums.has(w.wall), `Неверный номер стены ${w.wall}`);
      wallNums.add(w.wall);
      for (const k of ['old', ...METHOD_KEYS]) {
        assert(typeof w[k] === 'string' && w[k].length > 0, `Нет PNG ${k} на стене ${w.wall}`);
      }
    }
  }
}

export function prepare(data) {
  verify(data);
  const { cases } = data;
  const all = cases.map((_, i) => i);
  const firstOk = all.filter((i) => cases[i].first?.ok === true);
  const recFeedback = all.filter((i) => !cases[i].first?.ok && cases[i].methods.feedback?.ok === true);
  const recRule = all.filter((i) => !cases[i].first?.ok && cases[i].methods.rule?.ok === true);
  const recovered = all.filter(
    (i) => !cases[i].first?.ok && METHOD_KEYS.some((m) => cases[i].methods[m]?.ok === true)
  );
  const failed = all.filter(
    (i) => !cases[i].first?.ok && METHOD_KEYS.every((m) => cases[i].methods[m]?.ok !== true)
  );

  const initial = recFeedback[0] ?? recRule[0] ?? recovered[0] ?? 0;
  const initialMethod =
    !cases[initial].first?.ok && cases[initial].methods.feedback?.ok
      ? 'feedback'
      : !cases[initial].first?.ok && cases[initial].methods.rule?.ok
        ? 'rule'
        : 'feedback';

  const methodsSummary = {};
  for (const m of METHOD_KEYS) {
    const rec = cases.filter((c) => !c.first?.ok && c.methods[m]?.ok === true).length;
    const totalOk = firstOk.length + rec;
    methodsSummary[m] = { recovered: rec, totalOk };
  }

  const summary = {
    total: cases.length,
    possible: cases.filter((c) => c.possible).length,
    firstOk: firstOk.length,
    recoveredAny: recovered.length,
    failedAll: failed.length,
    methods: methodsSummary,
  };

  return {
    cases,
    initial,
    initialMethod,
    methodLabels: METHOD_LABELS,
    summary,
    filters: {
      all,
      recovered,
      feedback_ok: recFeedback,
      rule_ok: recRule,
      first_ok: firstOk,
      failed,
    },
  };
}

const PAGE_TEMPLATE = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Две попытки и причина отказа · GF8.30</title>
<style>
:root{
 --paper:#f6f5f0; --ink:#142e36; --muted:#485e64; --rule:#ced9d6;
 --green:#096855; --mint:#e1f1ea; --orange:#944717; --sand:#fff1df;
}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--paper);font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1180px,96%);margin:auto;padding:16px 0 32px}
h1,h2{font:normal clamp(25px,3.6vw,40px)/1.12 Georgia,serif;letter-spacing:-.02em;margin:14px 0 6px}
h2{font-size:21px;margin-top:8px}
p{margin:6px 0 11px}
a{color:inherit;text-underline-offset:3px}
header,figcaption,.values,nav,#walls,#methods,.pair,section{display:flex;align-items:center;justify-content:space-between;gap:12px}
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
#walls,#methods{border-radius:10px;padding:3px;gap:3px;background:#e4eae6;flex-wrap:wrap}
#walls [aria-pressed=true],#methods [aria-pressed=true]{background:var(--green);color:white}
#walls .changed::after{content:' •';color:var(--orange)}
#walls [aria-pressed=true].changed::after{color:#ffd8a8}
.controls-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin:0 0 12px}
.meta{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin:0 0 10px;font-size:14px}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12.5px;font-weight:600;white-space:nowrap}
.b-ok{background:var(--mint);color:var(--green)}
.b-fail{background:var(--sand);color:var(--orange)}
.b-base{background:#e6ecea;color:var(--ink)}
.pair,section{align-items:stretch}
figure,article{flex:1;min-width:0;margin:0}
figure{background:white;border:1px solid var(--rule);border-radius:12px;overflow:hidden;display:flex;flex-direction:column}
figcaption{background:#e8ede9;padding:9px 14px;font-weight:600}
#methodCard.is-ok{border-color:var(--green)}
#methodCard.is-ok figcaption{color:var(--green);background:var(--mint)}
#methodCard.is-fail{border-color:#d8a377}
#methodCard.is-fail figcaption{color:var(--orange);background:var(--sand)}
img{display:block;width:100%;height:clamp(190px,22vw,260px);object-fit:contain;background:white}
.values{border-top:1px solid var(--rule);padding:9px 14px;gap:10px;font-size:14px;flex-wrap:wrap;margin-top:auto}
.note-line{padding:0 14px 10px;font-size:13px;color:var(--muted)}
section{margin:14px 0 18px;border-top:1px solid var(--rule);padding-top:10px;gap:20px}
table{width:100%;background:white;border-collapse:collapse;font-size:13.5px}
td,th{padding:7px 8px;border-bottom:1px solid var(--rule);text-align:right}
th{text-align:left;font-weight:500}
thead th{background:#e9ede9;text-align:right}
thead th:first-child,tbody td:first-child{text-align:left}
#attempts tbody tr.pick-row{cursor:pointer}
#attempts tbody tr.pick-row:hover{background:#f0f5f2}
#attempts tbody tr.is-active{background:var(--mint);box-shadow:inset 3px 0 0 var(--green)}
footer{padding-top:12px;border-top:1px solid var(--rule)}
@media(max-width:860px){
 .pair,section{flex-direction:column}
 main{max-width:620px}
 header span{display:none}
 img{height:auto;max-height:260px}
 th,td{padding:6px 5px;overflow-wrap:anywhere}
 table{table-layout:fixed}
}
</style>
</head>
<body>
<main>
<header><strong>ИТМО / GF8.30</strong><span>Две попытки — первая общим правилом и 4 способа повторного выбора</span><a id="link">#дом/стена</a></header>
<h1>Повторная попытка с причиной отказа</h1>
<p>Просьба — расширить все окна гостиной на +10 см. Правки в других комнатах рассматриваются только как предложение до согласия. Первая попытка выполняется общим правилом. При отказе сравниваем 4 способа второй попытки — второй по исходному порядку правила, правило с причиной, MLP без причины и MLP с причиной.</p>

<nav aria-label="Выбор подборки и дома">
<label>Подборка<select id="filter"></select></label>
<label>Дом<select id="house"></select></label>
</nav>

<div class="controls-row">
<div id="methods" role="group" aria-label="Способ второй попытки"></div>
<div id="walls" role="group" aria-label="Стена фасада"></div>
</div>

<div class="meta" id="caseMeta"></div>

<div class="pair">
<figure id="oldCard">
 <figcaption><span>Исходный дом</span><span class="badge b-base">База</span></figcaption>
 <img alt="">
 <div class="values"><span>Правила A <b id="oldA"></b></span><span class="small">До правок</span></div>
</figure>
<figure id="methodCard">
 <figcaption><span id="methodTitle">Выбранный метод</span><span class="badge" id="methodBadge"></span></figcaption>
 <img alt="">
 <div class="values"><span>Правила A <b id="methodA"></b></span><span>Окон вне гостиных <b id="methodExtra"></b></span></div>
 <div class="note-line" id="methodNote"></div>
</figure>
</div>

<section>
<article>
<h2>Первая и 4 вторых попытки</h2>
<p class="small">Нажмите строку способа второй попытки, чтобы посмотреть его чертёж справа.</p>
<table id="attempts" aria-label="Ход первой и вторых попыток">
<thead><tr><th>Шаг и способ</th><th>Вариант</th><th>Итог и причина</th><th>A</th><th>Доп. окон</th></tr></thead>
<tbody></tbody>
</table>
</article>

<article>
<h2>Итоговые счётчики по всем домам</h2>
<p class="small" id="summaryNote"></p>
<table id="summary" aria-label="Сводка по методам">
<thead><tr><th>Способ второй попытки</th><th>Восстановлено на 2-й</th><th>Всего допущено (1+2)</th><th>От решаемых</th></tr></thead>
<tbody></tbody>
</table>
</article>
</section>

<footer>Синтетические дома. Эксперимент GF8.30. Допустимость проверяет код. Правки вне гостиной являются предложением до согласия. Инженерные нормы не проверялись.</footer>
</main>
<script id="payload" type="application/json">/*PAYLOAD*/</script>
<script>
'use strict';
const {cases,initial,initialMethod,methodLabels,summary,filters}=JSON.parse(document.getElementById('payload').textContent);
const get=id=>document.getElementById(id);
const filterEl=get('filter'),houseEl=get('house'),wallsEl=get('walls'),methodsEl=get('methods'),linkEl=get('link');
const methodOrder=['feedback','rule','blind','static'];
const filterLabels={
 all:'Все дома',
 recovered:'Помогла повторная попытка',
 feedback_ok:'Восстановил MLP с причиной',
 rule_ok:'Восстановило правило с причиной',
 first_ok:'Прошла с первой попытки',
 failed:'Отказ после двух попыток',
};
const pct=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:1})+'%';
const route=(id,wall)=>'#'+encodeURIComponent(id)+'/'+wall;

let curIdx=initial;
let curMethod=initialMethod;
let curWall=null;

function pickWall(c,m){
 const diff=c.walls.find(w=>w[m]!==w.old);
 if(diff)return diff.wall;
 const any=c.walls.find(w=>methodOrder.some(k=>w[k]!==w.old));
 return any?any.wall:c.walls[0].wall;
}

function populateFilters(){
 filterEl.replaceChildren();
 for(const [key,label] of Object.entries(filterLabels)){
  const o=document.createElement('option');
  o.value=key;
  o.disabled=filters[key].length===0;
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
  const tag=c.first?.ok
   ?'1-я ок'
   :methodOrder.some(m=>c.methods[m]?.ok)
    ?'2-я ок'
    :(c.first?.index===-1?'нет пробы':'отказ');
  o.textContent=\`\${c.id} · \${tag}\`;
  houseEl.append(o);
 }
 if(!list.includes(curIdx)&&list.length>0){
  curIdx=list[0];
  curWall=pickWall(cases[curIdx],curMethod);
 }
 if(cases[curIdx])houseEl.value=cases[curIdx].id;
}

function renderSummary(){
 const p=summary.possible;
 get('summaryNote').textContent=
  \`Всего \${summary.total} домов · решаемых \${p} · прошли с первой попытки \${summary.firstOk} · помогла повторная у \${summary.recoveredAny} · отказ у \${summary.failedAll}.\`;
 const share=n=>p>0?pct((100*n)/p):'—';
 const body=get('summary').querySelector('tbody');
 body.replaceChildren();
 for(const m of methodOrder){
  const s=summary.methods[m];
  const tr=document.createElement('tr');
  [methodLabels[m],String(s.recovered),\`\${s.totalOk}/\${summary.total}\`,share(s.totalOk)].forEach((v,idx)=>{
   const el=document.createElement(idx===0?'th':'td');
   el.textContent=v;tr.append(el);
  });
  body.append(tr);
 }
}

function renderCase(){
 const c=cases[curIdx];
 if(!c)return;
 const wallObj=c.walls.find(w=>w.wall===curWall)||c.walls[0];
 curWall=wallObj.wall;

 const h=route(c.id,curWall);
 if(location.hash!==h)history.replaceState(null,'',h);
 linkEl.href=h;linkEl.textContent=h;

 methodsEl.replaceChildren();
 for(const m of methodOrder){
  const btn=document.createElement('button');
  btn.type='button';
  btn.value=m;
  btn.setAttribute('aria-pressed',String(m===curMethod));
  btn.textContent=methodLabels[m];
  btn.onclick=()=>{curMethod=m;curWall=pickWall(c,curMethod);renderCase();};
  methodsEl.append(btn);
 }

 wallsEl.replaceChildren();
 for(const w of c.walls){
  const btn=document.createElement('button');
  btn.type='button';
  btn.value=String(w.wall);
  btn.setAttribute('aria-pressed',String(w.wall===curWall));
  if(w[curMethod]!==w.old)btn.className='changed';
  btn.textContent=\`Стена \${w.wall}\`;
  btn.onclick=()=>{curWall=w.wall;renderCase();};
  wallsEl.append(btn);
 }

 const meta=get('caseMeta');
 meta.replaceChildren();
 const b=document.createElement('span');
 b.className=c.possible?'badge b-ok':'badge b-fail';
 b.textContent=c.possible?'Есть решение в наборе':'Без решения в наборе';
 const info=document.createElement('span');
 info.className='small';
 const firstState=c.first?.ok?'прошла':(c.first?.index===-1?'нет пробы':'отказ');
 info.textContent=\`Дом \${c.id} · стена \${curWall} · первая попытка — \${firstState}\`;
 meta.append(b,info);

 const oldImg=get('oldCard').querySelector('img');
 oldImg.src='data:image/png;base64,'+wallObj.old;
 oldImg.alt=\`Исходный дом · \${c.id} · стена \${curWall}\`;
 get('oldA').textContent=pct(c.baseA);

 const second=c.methods[curMethod];
 const winAttempt=c.first?.ok?c.first:(second?.ok?second:null);
 const mCard=get('methodCard'),mBadge=get('methodBadge');
 get('methodTitle').textContent=methodLabels[curMethod];
 const mImg=mCard.querySelector('img');
 mImg.src='data:image/png;base64,'+wallObj[curMethod];
 mImg.alt=\`\${methodLabels[curMethod]} · \${c.id} · стена \${curWall}\`;

 if(winAttempt){
  mCard.className='is-ok';
  mBadge.className='badge b-ok';
  mBadge.textContent=c.first?.ok?'Прошла с 1-й':'Восстановлено на 2-й';
  get('methodA').textContent=pct(winAttempt.a);
  get('methodExtra').textContent=String(winAttempt.extra);
  get('methodNote').textContent=winAttempt.action||'Обычный монтаж';
 }else{
  const noProbe=c.first?.index===-1;
  mCard.className='is-fail';
  mBadge.className='badge b-fail';
  mBadge.textContent=noProbe?'Нет пробы · Исходник':'Отказ · Исходник';
  get('methodA').textContent=pct(c.baseA);
  get('methodExtra').textContent='0';
  const failReason=second?.reason||c.first?.reason||'';
  get('methodNote').textContent=failReason?\`Исходник — \${failReason}\`:'Исходник';
 }

 const tbody=get('attempts').querySelector('tbody');
 tbody.replaceChildren();
 const addRow=(title,att,methodKey)=>{
  const tr=document.createElement('tr');
  if(methodKey){
   tr.className=methodKey===curMethod?'pick-row is-active':'pick-row';
   tr.onclick=()=>{curMethod=methodKey;curWall=pickWall(c,curMethod);renderCase();};
  }
  const c1=document.createElement('td');c1.textContent=title;
  const c2=document.createElement('td');
  const c3=document.createElement('td');
  const c4=document.createElement('td');
  const c5=document.createElement('td');
  if(!att){
   c2.textContent='—';
   c3.textContent=c.first?.ok?'Не требовалась':(c.first?.index===-1?'Нет пробы':'Нет варианта');
   c4.textContent='—';
   c5.textContent='—';
  }else if(att.index===-1){
   c2.textContent='Нет пробы';
   c3.textContent=att.reason?\`Нет пробы — \${att.reason}\`:'Нет пробы';
   c4.textContent='—';
   c5.textContent='—';
  }else{
   c2.textContent=att.action||'Обычный монтаж';
   c3.textContent=att.ok?'Допущено':(att.reason||'Отказ');
   c4.textContent=att.ok?pct(att.a):'—';
   c5.textContent=String(att.extra);
  }
  tr.append(c1,c2,c3,c4,c5);
  tbody.append(tr);
 };
 addRow('1-я · Общее правило',c.first,null);
 for(const m of methodOrder){
  addRow('2-я · '+methodLabels[m],c.methods[m],m);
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
 curWall=cases[idx].walls.some(w=>w.wall===wNum)?wNum:pickWall(cases[idx],curMethod);
 filterEl.value='all';
 populateHouses();
 renderCase();
 return true;
}

populateFilters();
renderSummary();
if(!applyHash()){
 curWall=pickWall(cases[curIdx],curMethod);
 populateHouses();
 renderCase();
}

filterEl.onchange=()=>{populateHouses();renderCase();};
houseEl.onchange=()=>{
 const idx=cases.findIndex(c=>c.id===houseEl.value);
 if(idx>=0){curIdx=idx;curWall=pickWall(cases[curIdx],curMethod);renderCase();}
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
  const root = 'outputs/gf830/';
  const outPath = `${root}index.html`;
  assert(!existsSync(outPath), `Файл уже существует (перезапись запрещена): ${outPath}`);
  const tmp = `${root}index.${process.pid}.tmp`;
  const data = JSON.parse(readFileSync(`${root}gallery.json`, 'utf8'));
  writeFileSync(tmp, build(data), 'utf8');
  renameSync(tmp, outPath);
}

import assert from 'node:assert/strict';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const METHOD_KEYS = ['net', 'control', 'rule', 'best', 'old'];
const METHOD_LABELS = Object.freeze({
  net: 'Сеть с местом конфликта',
  control: 'Контроль (без места конфликта)',
  rule: 'Правило',
  best: 'Полный просмотр',
  old: 'Замороженная сеть GF8.32',
});

function assertPct(val, label) {
  assert(
    typeof val === 'number' && Number.isFinite(val) && val >= 0 && val <= 100,
    `Некорректное значение ${label} вне 0..100`
  );
}

function validateMethod(m, label) {
  assert(m && typeof m === 'object', `Нет объекта ${label}`);
  assert(typeof m.ok === 'boolean', `Нет boolean ok в ${label}`);
  assertPct(m.a, `${label}.a`);
  assert(Number.isInteger(m.extra) && m.extra >= 0, `Неверное extra в ${label}`);
  assert(typeof m.action === 'string', `Поле action в ${label} должно быть строкой`);
  assert(Array.isArray(m.changes), `Нет массива changes в ${label}`);
  for (const ch of m.changes) {
    assert(Number.isInteger(ch.wall) && ch.wall >= 1, `Неверный номер стены в ${label}`);
    assert(Number.isInteger(ch.opening) && ch.opening >= 1, `Неверный номер окна в ${label}`);
    assert(typeof ch.living === 'boolean', `Неверный флаг living в ${label}`);
    assert(Number.isInteger(ch.shift), `shift в ${label} должен быть целым числом см`);
    assert(Number.isInteger(ch.sill), `sill в ${label} должен быть целым числом см`);
  }
}

export function pickWall(c, method) {
  if (method === 'net' || method === 'control') {
    const diffNC = c.walls.find((w) => w.net !== w.control);
    if (diffNC) return diffNC.wall;
  }
  const m = c.methods[method];
  const ss = (m?.changes || []).find((ch) => ch.shift !== 0 || ch.sill !== 0);
  if (ss && c.walls.some((w) => w.wall === ss.wall)) return ss.wall;
  const anyChange = (m?.changes || [])[0];
  if (anyChange && c.walls.some((w) => w.wall === anyChange.wall)) return anyChange.wall;
  const diffImg = c.walls.find((w) => w[method] !== w.source);
  return diffImg ? diffImg.wall : c.walls[0].wall;
}

function verify({ cases }) {
  assert(Array.isArray(cases) && cases.length > 0, 'Нет домов');
  const ids = new Set();
  for (const c of cases) {
    assert(typeof c.id === 'string' && c.id.length > 0 && !ids.has(c.id), `Неверный или повторный дом ${c.id}`);
    ids.add(c.id);
    assertPct(c.baseA, `${c.id}.baseA`);
    assert(typeof c.oldPossible === 'boolean', `Нет boolean oldPossible у ${c.id}`);
    assert(typeof c.possible === 'boolean', `Нет boolean possible у ${c.id}`);
    assert(typeof c.focus === 'string', `Поле focus у ${c.id} должно быть строкой`);
    assert(c.methods && typeof c.methods === 'object', `Нет methods у ${c.id}`);
    for (const k of METHOD_KEYS) {
      validateMethod(c.methods[k], `${c.id}.methods.${k}`);
    }
    assert(Array.isArray(c.issues) && c.issues.every((x) => typeof x === 'string'), `Неверный issues у ${c.id}`);
    assert(Array.isArray(c.walls) && c.walls.length > 0, `Нет стен у ${c.id}`);
    const wallNums = new Set();
    for (const w of c.walls) {
      assert(Number.isInteger(w.wall) && w.wall >= 1 && !wallNums.has(w.wall), `Неверный номер стены ${w.wall}`);
      wallNums.add(w.wall);
      for (const k of ['source', ...METHOD_KEYS]) {
        assert(typeof w[k] === 'string' && w[k].length > 0, `Нет PNG ${k} на стене ${w.wall}`);
      }
    }
  }
}

function differsNetControl(c) {
  return (
    c.methods.net.ok !== c.methods.control.ok ||
    c.methods.net.action !== c.methods.control.action ||
    c.methods.net.extra !== c.methods.control.extra
  );
}

export function prepare(data) {
  verify(data);
  const { cases } = data;
  const all = cases.map((_, i) => i);
  const netVsCtrl = all.filter((i) => cases[i].methods.net.ok && !cases[i].methods.control.ok);
  const ctrlVsNet = all.filter((i) => !cases[i].methods.net.ok && cases[i].methods.control.ok);
  const diffNC = all.filter((i) => differsNetControl(cases[i]));
  const newNet = all.filter((i) => !cases[i].methods.old.ok && cases[i].methods.net.ok);
  const okNet = all.filter((i) => cases[i].methods.net.ok);
  const refusal = all.filter((i) => !cases[i].methods.best.ok);

  const initial = netVsCtrl[0] ?? ctrlVsNet[0] ?? diffNC[0] ?? newNet[0] ?? okNet[0] ?? 0;
  const initialMethod = 'net';

  const methodsSummary = {};
  for (const k of METHOD_KEYS) {
    const ok = cases.filter((c) => c.methods[k].ok).length;
    const gained = cases.filter((c) => !c.methods.old.ok && c.methods[k].ok).length;
    methodsSummary[k] = { ok, gained, pct: (100 * ok) / cases.length };
  }

  const summary = {
    total: cases.length,
    oldPossible: cases.filter((c) => c.oldPossible).length,
    possible: cases.filter((c) => c.possible).length,
    diffNC: diffNC.length,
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
      diff_nc: diffNC,
      net_vs_ctrl: netVsCtrl,
      new_net: newNet,
      ok_net: okNet,
      refusal,
    },
  };
}

const PAGE_TEMPLATE = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Место конфликта при повторном выборе · GF8.33</title>
<style>
:root{
 --paper:#f6f5f0; --ink:#142e36; --muted:#485e64; --rule:#ced9d6;
 --green:#096855; --mint:#e1f1ea; --orange:#944717; --sand:#fff1df;
}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--paper);font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1200px,96%);margin:auto;padding:16px 0 32px}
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
.focus-box{padding:8px 13px;background:var(--mint);color:var(--green);border-left:3px solid var(--green);margin:0 0 12px;font-size:14px}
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
#issues{padding:9px 14px;background:var(--sand);color:var(--orange);border-left:3px solid;margin:12px 0;font-size:14px}
ul{margin:4px 0;padding-left:20px}
section{margin:14px 0 18px;border-top:1px solid var(--rule);padding-top:10px;gap:20px}
table{width:100%;background:white;border-collapse:collapse;font-size:13.5px}
td,th{padding:7px 8px;border-bottom:1px solid var(--rule);text-align:right}
th{text-align:left;font-weight:500}
thead th{background:#e9ede9;text-align:right}
thead th:first-child,tbody td:first-child{text-align:left}
#changes tbody tr.wall-row{cursor:pointer}
#changes tbody tr.wall-row:hover{background:#f0f5f2}
#changes tbody tr.is-active{background:var(--mint);box-shadow:inset 3px 0 0 var(--green)}
.tag-req{color:var(--green);font-weight:600}
.tag-coord{color:var(--orange);font-weight:600}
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
<header><strong>ИТМО / GF8.33</strong><span>Сравнение 5 методов с местом конфликта · 48 домов 691</span><a id="link">#дом/стена</a></header>
<h1>Учёт места конфликта на дополнительном ходе</h1>
<p>Сравниваем 5 методов на 48 новых домах 691 — замороженную сеть GF8.32, правило, контрольную сеть без места конфликта, сеть с местом конфликта первых двух проб и полный просмотр дополнительных вариантов при том же старте. Сдвиги центра, подоконник и окна других комнат требуют согласования.</p>

<nav aria-label="Выбор подборки и дома">
<label>Подборка<select id="filter"></select></label>
<label>Дом<select id="house"></select></label>
</nav>

<div class="controls-row">
<div id="methods" role="group" aria-label="Выбор метода"></div>
<div id="walls" role="group" aria-label="Стена фасада"></div>
</div>

<div class="meta" id="caseMeta"></div>
<div class="focus-box" id="focusBox" hidden></div>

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

<aside id="issues" hidden><strong>Причины отказов и ограничения</strong><ul></ul></aside>

<section>
<article>
<h2>Изменения окон выбранного метода</h2>
<p class="small">Ширина каждого указанного окна увеличена на +10 см. Нажмите строку, чтобы перейти на стену.</p>
<table id="changes" aria-label="Список изменений окон">
<thead><tr><th>Стена и окно</th><th>Тип</th><th>Сдвиг центра</th><th>Подоконник</th></tr></thead>
<tbody></tbody>
</table>
</article>

<article>
<h2>Сводка по 48 домам 691</h2>
<p class="small" id="summaryNote"></p>
<table id="summary" aria-label="Сводка по 5 методам">
<thead><tr><th>Метод</th><th>Допущено</th><th>Доля</th><th>Новых сверх GF8.32</th></tr></thead>
<tbody></tbody>
</table>
</article>
</section>

<footer>Синтетические дома. Исследование GF8.33. Допустимость проверяет код, сдвиги центра, подоконник и окна других комнат требуют согласования. Инженерные нормы не проверялись.</footer>
</main>
<script id="payload" type="application/json">/*PAYLOAD*/</script>
<script>
'use strict';
const {cases,initial,initialMethod,methodLabels,summary,filters}=JSON.parse(document.getElementById('payload').textContent);
const get=id=>document.getElementById(id);
const filterEl=get('filter'),houseEl=get('house'),wallsEl=get('walls'),methodsEl=get('methods'),linkEl=get('link');
const methodOrder=['net','control','rule','best','old'];
const filterLabels={
 all:'Все дома',
 diff_nc:'Отличия сети и контроля',
 net_vs_ctrl:'Сеть прошла, контроль нет',
 new_net:'Успех доп. хода сети',
 ok_net:'Успех сети',
 refusal:'Отказ',
};
const pct=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:1})+'%';
const fmtCm=x=>x===0?'0 см':(x>0?'+':'−')+Math.abs(x)+' см';
const route=(id,wall)=>'#'+encodeURIComponent(id)+'/'+wall;

let curIdx=initial;
let curMethod=initialMethod;
let curWall=null;

function pickWall(c,mKey){
 if(mKey==='net'||mKey==='control'){
  const diffNC=c.walls.find(w=>w.net!==w.control);
  if(diffNC)return diffNC.wall;
 }
 const m=c.methods[mKey];
 const ss=(m?.changes||[]).find(ch=>ch.shift!==0||ch.sill!==0);
 if(ss&&c.walls.some(w=>w.wall===ss.wall))return ss.wall;
 const any=(m?.changes||[])[0];
 if(any&&c.walls.some(w=>w.wall===any.wall))return any.wall;
 const diff=c.walls.find(w=>w[mKey]!==w.source);
 return diff?diff.wall:c.walls[0].wall;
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
  const tag=c.methods.net.ok&&!c.methods.control.ok
   ?'сеть > контроль'
   :!c.methods.net.ok&&c.methods.control.ok
    ?'контроль > сеть'
    :c.methods.net.ok?'сеть ок':'отказ';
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
 get('summaryNote').textContent=
  \`Всего \${summary.total} домов · старый успех GF8.32 у \${summary.oldPossible} · полный просмотр \${summary.possible} · отличия сети и контроля у \${summary.diffNC}.\`;
 const body=get('summary').querySelector('tbody');
 body.replaceChildren();
 for(const k of methodOrder){
  const s=summary.methods[k];
  const tr=document.createElement('tr');
  [methodLabels[k],\`\${s.ok}/\${summary.total}\`,pct(s.pct),k==='old'?'—':\`+\${s.gained}\`].forEach((v,idx)=>{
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
 for(const k of methodOrder){
  const btn=document.createElement('button');
  btn.type='button';
  btn.value=k;
  btn.setAttribute('aria-pressed',String(k===curMethod));
  btn.textContent=methodLabels[k];
  btn.onclick=()=>{curMethod=k;curWall=pickWall(c,curMethod);renderCase();};
  methodsEl.append(btn);
 }

 wallsEl.replaceChildren();
 for(const w of c.walls){
  const btn=document.createElement('button');
  btn.type='button';
  btn.value=String(w.wall);
  btn.setAttribute('aria-pressed',String(w.wall===curWall));
  if(w[curMethod]!==w.source)btn.className='changed';
  btn.textContent=\`Стена \${w.wall}\`;
  btn.onclick=()=>{curWall=w.wall;renderCase();};
  wallsEl.append(btn);
 }

 const meta=get('caseMeta');
 meta.replaceChildren();
 const b=document.createElement('span');
 b.className=c.possible?'badge b-ok':'badge b-fail';
 b.textContent=c.oldPossible?'Успех уже в GF8.32':c.possible?'Есть доп. решение':'Без решения';
 const info=document.createElement('span');
 info.className='small';
 info.textContent=\`Дом \${c.id} · стена \${curWall} · сеть \${c.methods.net.ok?'ок':'отказ'}, контроль \${c.methods.control.ok?'ок':'отказ'}\`;
 meta.append(b,info);

 const focusBox=get('focusBox');
 if(c.focus){
  focusBox.hidden=false;
  focusBox.textContent=\`Места конфликта первых двух проб — \${c.focus}\`;
 }else{
  focusBox.hidden=true;
  focusBox.textContent='';
 }

 const oldImg=get('oldCard').querySelector('img');
 oldImg.src='data:image/png;base64,'+wallObj.source;
 oldImg.alt=\`Исходный дом · \${c.id} · стена \${curWall}\`;
 get('oldA').textContent=pct(c.baseA);

 const m=c.methods[curMethod];
 const mCard=get('methodCard'),mBadge=get('methodBadge');
 get('methodTitle').textContent=methodLabels[curMethod];
 const mImg=mCard.querySelector('img');
 mImg.src='data:image/png;base64,'+wallObj[curMethod];
 mImg.alt=\`\${methodLabels[curMethod]} · \${c.id} · стена \${curWall}\`;

 if(m.ok){
  mCard.className='is-ok';
  mBadge.className='badge b-ok';
  mBadge.textContent='Допущено';
  get('methodA').textContent=pct(m.a);
  get('methodExtra').textContent=String(m.extra);
  get('methodNote').textContent=m.action||'Обычный монтаж';
 }else{
  mCard.className='is-fail';
  mBadge.className='badge b-fail';
  mBadge.textContent='Отказ · Исходник';
  get('methodA').textContent=pct(c.baseA);
  get('methodExtra').textContent='0';
  get('methodNote').textContent=m.action?\`Исходник — \${m.action}\`:'Исходник';
 }

 const tbody=get('changes').querySelector('tbody');
 tbody.replaceChildren();
 if(m.changes.length===0){
  const tr=document.createElement('tr');
  const td=document.createElement('td');
  td.colSpan=4;td.className='small';
  td.textContent='Изменений окон нет.';
  tr.append(td);tbody.append(tr);
 }else{
  for(const ch of m.changes){
   const tr=document.createElement('tr');
   tr.className=ch.wall===curWall?'wall-row is-active':'wall-row';
   tr.onclick=()=>{curWall=ch.wall;renderCase();};
   const c1=document.createElement('td');c1.textContent=\`Стена \${ch.wall}, окно \${ch.opening}\`;
   const c2=document.createElement('td');
   c2.className=ch.living?'tag-req':'tag-coord';
   c2.textContent=ch.living?'Гостиная (+10 см)':'Вне гостиной (+10 см)';
   const c3=document.createElement('td');c3.textContent=fmtCm(ch.shift);
   const c4=document.createElement('td');c4.textContent=fmtCm(ch.sill);
   tr.append(c1,c2,c3,c4);tbody.append(tr);
  }
 }

 const issuesBox=get('issues');
 const ul=issuesBox.querySelector('ul');
 ul.replaceChildren();
 if(c.issues.length>0){
  issuesBox.hidden=false;
  for(const text of c.issues){
   const li=document.createElement('li');
   li.textContent=text;ul.append(li);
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
  const root = 'outputs/gf833/';
  const tmp = `${root}index.${process.pid}.tmp`;
  const data = JSON.parse(readFileSync(`${root}gallery.json`, 'utf8'));
  writeFileSync(tmp, build(data), 'utf8');
  renameSync(tmp, `${root}index.html`);
}

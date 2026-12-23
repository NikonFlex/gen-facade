import assert from 'node:assert/strict';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

function ok1(arr) {
  return arr.length >= 1 && arr[0].ok === true;
}

function ok2(arr) {
  return arr.some((t) => t.ok === true);
}

export function pickWall(c) {
  const diff = c.walls.find((w) => w.net !== w.rule);
  if (diff) return diff.wall;
  const changed = c.walls.find((w) => w.net !== w.old || w.rule !== w.old);
  return changed ? changed.wall : c.walls[0].wall;
}

function validateAttempts(arr, label) {
  assert(Array.isArray(arr) && arr.length <= 2, `${label}: должно быть 0..2 попытки`);
  for (let i = 0; i < arr.length; i++) {
    const t = arr[i];
    assert(t && typeof t === 'object', `${label}[${i}]: не объект`);
    assert(typeof t.label === 'string', `${label}[${i}]: нет label`);
    assert(typeof t.ok === 'boolean', `${label}[${i}]: нет ok`);
    assert(typeof t.reason === 'string', `${label}[${i}]: нет reason`);
    assert(Number.isInteger(t.extra) && t.extra >= 0, `${label}[${i}]: некорректное extra`);
    if (t.ok) {
      assert(
        typeof t.a === 'number' && Number.isFinite(t.a) && t.a >= 0 && t.a <= 100,
        `${label}[${i}]: некорректное a при ok`
      );
    } else {
      assert(t.a === null, `${label}[${i}]: a должно быть null при отказе`);
    }
  }
}

function verify({ cases }) {
  assert(Array.isArray(cases) && cases.length > 0, 'Нет домов');
  const ids = new Set();
  for (const c of cases) {
    assert(typeof c.id === 'string' && c.id.length > 0 && !ids.has(c.id), `Неверный или повторный дом: ${c.id}`);
    ids.add(c.id);
    validateAttempts(c.rule, `${c.id}.rule`);
    validateAttempts(c.net, `${c.id}.net`);
    assert(typeof c.possible === 'boolean', `${c.id}: нет boolean possible`);
    assert(Array.isArray(c.issues) && c.issues.every((x) => typeof x === 'string'), `${c.id}: неверный issues`);
    assert(Array.isArray(c.walls) && c.walls.length > 0, `${c.id}: нет стен`);

    const wallNums = new Set();
    for (const w of c.walls) {
      assert(Number.isInteger(w.wall) && w.wall >= 1 && !wallNums.has(w.wall), `${c.id}: неверный номер стены ${w.wall}`);
      wallNums.add(w.wall);
      for (const k of ['old', 'net', 'rule']) {
        assert(typeof w[k] === 'string' && w[k].length > 0, `${c.id} стена ${w.wall}: нет PNG ${k}`);
      }
    }
  }
}

export function prepare(data) {
  verify(data);
  const { cases } = data;
  const all = cases.map((_, i) => i);
  const diff1 = all.filter((i) => ok1(cases[i].net) !== ok1(cases[i].rule));
  const diff = all.filter(
    (i) => ok1(cases[i].net) !== ok1(cases[i].rule) || ok2(cases[i].net) !== ok2(cases[i].rule)
  );
  const netWin1 = all.filter((i) => ok1(cases[i].net) && !ok1(cases[i].rule));
  const ruleWin1 = all.filter((i) => ok1(cases[i].rule) && !ok1(cases[i].net));
  const blocked = all.filter((i) => !cases[i].possible);

  const initial = netWin1[0] ?? diff1[0] ?? diff[0] ?? 0;

  const summary = {
    total: cases.length,
    possible: cases.filter((c) => c.possible).length,
    rule1: cases.filter((c) => ok1(c.rule)).length,
    rule2: cases.filter((c) => ok2(c.rule)).length,
    net1: cases.filter((c) => ok1(c.net)).length,
    net2: cases.filter((c) => ok2(c.net)).length,
    diff1: diff1.length,
  };

  return {
    initial,
    summary,
    filters: { all, diff, net_win1: netWin1, rule_win1: ruleWin1, blocked },
  };
}

const PAGE_TEMPLATE = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Выбор первой попытки · GF8.25</title>
<style>
:root{
 --paper:#f6f5f0; --ink:#142e36; --muted:#485e64; --rule:#ced9d6;
 --green:#096855; --mint:#e1f1ea; --orange:#944717; --sand:#fff1df;
}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--paper);font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1200px,96%);margin:auto;padding:16px 0 32px}
h1,h2{font:normal clamp(25px,3.6vw,40px)/1.12 Georgia,serif;letter-spacing:-.02em;margin:14px 0 6px}
h2{font-size:22px;margin-top:8px}
p{margin:6px 0 11px}
a{color:inherit;text-underline-offset:3px}
header,figcaption,.values,nav,#walls,.pair,section{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{border-bottom:1px solid var(--rule);padding:0 0 10px;font-size:14px;color:var(--green)}
header strong{letter-spacing:.08em}
header span{flex:auto}
.small,footer,label,th{color:var(--muted);font-size:13.5px}
nav{margin:14px 0;align-items:flex-end;flex-wrap:wrap}
label{flex:1;min-width:min(100%,260px)}
select,button{font:500 14.5px system-ui;color:var(--ink);border-radius:8px;padding:8px 12px;cursor:pointer}
select{display:block;width:100%;margin-top:4px;background:white;border:1px solid #aebfb9}
button{color:inherit;background:none;border:none}
select:hover,button:hover{box-shadow:inset 0 0 0 1px var(--green)}
:focus-visible{outline:2px solid var(--orange);outline-offset:2px}
#walls{border-radius:10px;padding:3px;gap:3px;background:#e4eae6;flex-wrap:wrap}
#walls [aria-pressed=true]{background:var(--green);color:white}
#walls .changed::after{content:' •';color:var(--orange)}
#walls [aria-pressed=true].changed::after{color:#ffd8a8}
.meta{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin:0 0 12px;font-size:14px}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12.5px;font-weight:600;white-space:nowrap}
.b-ok{background:var(--mint);color:var(--green)}
.b-fail{background:var(--sand);color:var(--orange)}
.b-base{background:#e6ecea;color:var(--ink)}
.pair,section{align-items:stretch}
figure,article{flex:1;min-width:0;margin:0}
figure{background:white;border:1px solid var(--rule);border-radius:12px;overflow:hidden;display:flex;flex-direction:column}
figcaption{background:#e8ede9;padding:8px 12px;font-weight:600;font-size:14px}
figure.is-ok{border-color:var(--green)}
figure.is-ok figcaption{color:var(--green);background:var(--mint)}
figure.is-fail{border-color:#d8a377}
figure.is-fail figcaption{color:var(--orange);background:var(--sand)}
img{display:block;width:100%;height:clamp(175px,18vw,235px);object-fit:contain;background:white}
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
footer{padding-top:12px;border-top:1px solid var(--rule)}
@media(max-width:920px){
 .pair,section{flex-direction:column}
 main{max-width:640px}
 header span{display:none}
 img{height:auto;max-height:250px}
 th,td{padding:6px 5px;overflow-wrap:anywhere}
 table{table-layout:fixed}
}
</style>
</head>
<body>
<main>
<header><strong>ИТМО / GF8.25</strong><span>Сеть MLP против правила · 1 и 2 попытки</span><a id="link">#дом/стена</a></header>
<h1>Выбор первой попытки · сеть MLP и правило</h1>
<p>Задача — расширить все окна гостиных на 10 см с сохранением декора, света в контрольных точках и композиции. Обученная сеть MLP выбирает вариант по признакам дома до проб, допустимость проверяет код.</p>

<nav aria-label="Выбор дома и стены">
<label>Подборка<select id="filter"></select></label>
<label>Дом<select id="house"></select></label>
<div id="walls" role="group" aria-label="Стена фасада"></div>
</nav>

<div class="meta" id="caseMeta"></div>

<div class="pair">
<figure id="oldCard">
 <figcaption><span>Исходный дом</span><span class="badge b-base">База</span></figcaption>
 <img alt="">
 <div class="values"><span class="small">До правок</span></div>
</figure>
<figure id="netCard">
 <figcaption><span>Сеть MLP · 1-я попытка</span><span class="badge" id="netBadge"></span></figcaption>
 <img alt="">
 <div class="values"><span id="netA"></span><span id="netExtra" class="small"></span></div>
 <div class="note-line" id="netNote"></div>
</figure>
<figure id="ruleCard">
 <figcaption><span>Правило · 1-я попытка</span><span class="badge" id="ruleBadge"></span></figcaption>
 <img alt="">
 <div class="values"><span id="ruleA"></span><span id="ruleExtra" class="small"></span></div>
 <div class="note-line" id="ruleNote"></div>
</figure>
</div>

<p class="small">На трёх чертежах показана выбранная стена исходного дома и результат каждого метода после первой попытки. При отказе сохраняется исходный дом. Число окон вне гостиных относится к предложенной правке. A показывает долю выполненных архитектурных рекомендаций.</p>

<aside id="issues" hidden><strong>Ограничения дома</strong><ul></ul></aside>

<section>
<article>
<h2>Попытки 1 и 2 по выбранному дому</h2>
<table id="attempts" aria-label="Ход попыток">
<thead><tr><th>Метод и шаг</th><th>Предложение</th><th>Итог</th><th>A</th></tr></thead>
<tbody></tbody>
</table>
</article>

<article>
<h2>Сводка по всем домам</h2>
<p class="small" id="summaryNote"></p>
<table id="summary" aria-label="Сводка по серии">
<thead><tr><th>Метод</th><th>За 1 попытку</th><th>За 2 попытки</th><th>Из решаемых за 2</th></tr></thead>
<tbody></tbody>
</table>
</article>
</section>

<footer>Синтетические дома. Эксперимент GF8.25. Сеть MLP выбирает вариант по признакам дома до проб, допустимость проверяет код. Инженерная пригодность и строительные нормы не проверялись.</footer>
</main>
<script id="payload" type="application/json">/*PAYLOAD*/</script>
<script>
'use strict';
const {cases,initial,summary,filters}=JSON.parse(document.getElementById('payload').textContent);
const get=id=>document.getElementById(id);
const filterEl=get('filter'),houseEl=get('house'),wallsEl=get('walls'),linkEl=get('link');
const filterLabels={
 all:'Все дома',
 diff:'Расхождения сети и правила',
 net_win1:'Сеть прошла с 1-й, правило нет',
 rule_win1:'Правило прошло с 1-й, сеть нет',
 blocked:'Без решения в наборе',
};
const pct=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:1})+'%';
const route=(id,wall)=>'#'+encodeURIComponent(id)+'/'+wall;

let curIdx=initial;
let curWall=null;

function pickWall(c){
 const diff=c.walls.find(w=>w.net!==w.rule);
 if(diff)return diff.wall;
 const changed=c.walls.find(w=>w.net!==w.old||w.rule!==w.old);
 return changed?changed.wall:c.walls[0].wall;
}

function populateFilters(){
 filterEl.replaceChildren();
 for(const [key,label] of Object.entries(filterLabels)){
  const opt=document.createElement('option');
  opt.value=key;
  opt.textContent=\`\${label} (\${filters[key].length})\`;
  filterEl.append(opt);
 }
}

function populateHouses(){
 const list=filters[filterEl.value]||filters.all;
 houseEl.replaceChildren();
 for(const i of list){
  const c=cases[i];
  const n1=c.net[0]?.ok?'+':'−';
  const r1=c.rule[0]?.ok?'+':'−';
  const opt=document.createElement('option');
  opt.value=c.id;
  opt.textContent=\`\${c.id} · сеть \${n1} / правило \${r1}\`;
  houseEl.append(opt);
 }
 if(!list.includes(curIdx)&&list.length>0){
  curIdx=list[0];
  curWall=pickWall(cases[curIdx]);
 }
 houseEl.value=cases[curIdx].id;
}

function renderSummary(){
 const p=summary.possible;
 get('summaryNote').textContent=
  \`Всего \${summary.total} домов · решение в наборе есть для \${p} · расхождений на 1-й попытке \${summary.diff1}.\`;
 const share=n=>p>0?pct((100*n)/p):'—';
 const rows=[
  ['Правило',\`\${summary.rule1}/\${summary.total}\`,\`\${summary.rule2}/\${summary.total}\`,share(summary.rule2)],
  ['Сеть MLP',\`\${summary.net1}/\${summary.total}\`,\`\${summary.net2}/\${summary.total}\`,share(summary.net2)],
 ];
 const body=get('summary').querySelector('tbody');
 body.replaceChildren();
 for(const r of rows){
  const tr=document.createElement('tr');
  r.forEach((cell,idx)=>{
   const el=document.createElement(idx===0?'th':'td');
   el.textContent=cell;
   tr.append(el);
  });
  body.append(tr);
 }
}

function fillCard(cardId,badgeId,aId,extraId,noteId,attempt,imgB64,altText){
 const card=get(cardId),badge=get(badgeId);
 card.querySelector('img').src='data:image/png;base64,'+imgB64;
 card.querySelector('img').alt=altText;
 if(!attempt){
  card.className='';
  badge.className='badge b-base';
  badge.textContent='Нет пробы';
  get(aId).textContent='A —';
  get(extraId).textContent='';
  get(noteId).textContent='Геометрическая проверка исключила все варианты.';
  return;
 }
 if(attempt.ok){
  card.className='is-ok';
  badge.className='badge b-ok';
  badge.textContent='Допущено';
  get(aId).textContent='A '+pct(attempt.a);
  get(extraId).textContent=\`окон вне гостиных \${attempt.extra}\`;
  get(noteId).textContent=attempt.label;
 }else{
  card.className='is-fail';
  badge.className='badge b-fail';
  badge.textContent='Отказ';
  get(aId).textContent='Исходный дом';
  get(extraId).textContent=\`окон вне гостиных \${attempt.extra}\`;
  get(noteId).textContent=attempt.reason?\`\${attempt.label} — \${attempt.reason}\`:attempt.label;
 }
}

function renderCase(){
 const c=cases[curIdx];
 const wallObj=c.walls.find(w=>w.wall===curWall)||c.walls[0];
 curWall=wallObj.wall;

 const h=route(c.id,curWall);
 if(location.hash!==h)history.replaceState(null,'',h);
 linkEl.href=h;
 linkEl.textContent=h;

 wallsEl.replaceChildren();
 for(const w of c.walls){
  const btn=document.createElement('button');
  btn.type='button';
  btn.value=String(w.wall);
  btn.setAttribute('aria-pressed',String(w.wall===curWall));
  if(w.net!==w.rule)btn.className='changed';
  btn.textContent=\`Стена \${w.wall}\`;
  btn.onclick=()=>{curWall=w.wall;renderCase();};
  wallsEl.append(btn);
 }

 const meta=get('caseMeta');
 meta.replaceChildren();
 const b=document.createElement('span');
 b.className=c.possible?'badge b-ok':'badge b-fail';
 b.textContent=c.possible?'Есть решение':'В этом наборе решения нет';
 const info=document.createElement('span');
 info.className='small';
 info.textContent=\`Дом \${c.id} · стена \${curWall} · попыток сети \${c.net.length}, правила \${c.rule.length}\`;
 meta.append(b,info);

 const oldImg=get('oldCard').querySelector('img');
 oldImg.src='data:image/png;base64,'+wallObj.old;
 oldImg.alt=\`Исходный дом · \${c.id} · стена \${curWall}\`;

 fillCard('netCard','netBadge','netA','netExtra','netNote',c.net[0],wallObj.net,\`Сеть MLP · \${c.id} · стена \${curWall}\`);
 fillCard('ruleCard','ruleBadge','ruleA','ruleExtra','ruleNote',c.rule[0],wallObj.rule,\`Правило · \${c.id} · стена \${curWall}\`);

 const tbody=get('attempts').querySelector('tbody');
 tbody.replaceChildren();
 const entries=[
  ...c.net.map((t,i)=>[\`Сеть MLP · попытка \${i+1}\`,t]),
  ...c.rule.map((t,i)=>[\`Правило · попытка \${i+1}\`,t]),
 ];
 if(entries.length===0){
  const tr=document.createElement('tr');
  const td=document.createElement('td');
  td.colSpan=4;
  td.className='small';
  td.textContent='Попыток нет.';
  tr.append(td);
  tbody.append(tr);
 }else{
  for(const [name,t] of entries){
   const tr=document.createElement('tr');
   const c1=document.createElement('td');
   c1.textContent=name;
   const c2=document.createElement('td');
   c2.textContent=t.label+' · окон вне гостиных '+t.extra;
   const c3=document.createElement('td');
   c3.textContent=t.ok?'Допущено':(t.reason||'Отказ');
   const c4=document.createElement('td');
   c4.textContent=t.ok?pct(t.a):'—';
   tr.append(c1,c2,c3,c4);
   tbody.append(tr);
  }
 }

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
  const payload = { cases: data.cases, ...prepare(data) };
  return PAGE_TEMPLATE.replace('/*PAYLOAD*/', () => JSON.stringify(payload).replaceAll('<', '\\u003c'));
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const root = 'outputs/gf825/';
  const tmp = `${root}index.${process.pid}.tmp`;
  const data = JSON.parse(readFileSync(`${root}gallery.json`, 'utf8'));
  writeFileSync(tmp, build(data), 'utf8');
  renameSync(tmp, `${root}index.html`);
}

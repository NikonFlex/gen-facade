import assert from 'node:assert/strict';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

function assertPct(val, label) {
  assert(
    typeof val === 'number' && Number.isFinite(val) && val >= 0 && val <= 100,
    `Некорректное значение ${label} вне 0..100`
  );
}

function assertUnitOrNull(val, label) {
  if (val === null) return;
  assert(
    typeof val === 'number' && Number.isFinite(val) && val >= 0 && val <= 1,
    `Некорректное значение ${label} вне 0..1`
  );
}

function validateSide(side, label) {
  assert(side && typeof side === 'object', `Нет блока ${label}`);
  assert(typeof side.ok === 'boolean', `Нет boolean ok в ${label}`);
  assert(Number.isInteger(side.index) && side.index >= -1, `Некорректный index в ${label}`);
  assertPct(side.a, `${label}.a`);
  assert(Number.isInteger(side.extra) && side.extra >= 0, `Некорректное extra в ${label}`);
  assert(typeof side.action === 'string', `Поле action в ${label} должно быть строкой`);
  assert(typeof side.reason === 'string', `Поле reason в ${label} должно быть строкой`);
  assertUnitOrNull(side.decor, `${label}.decor`);
  assertUnitOrNull(side.prob, `${label}.prob`);
}

export function pickWall(c) {
  const diff = c.walls.find((w) => w.net !== w.rule);
  if (diff) return diff.wall;
  const changed = c.walls.find((w) => w.net !== w.old || w.rule !== w.old);
  return changed ? changed.wall : c.walls[0].wall;
}

function verify({ cases }) {
  assert(Array.isArray(cases) && cases.length > 0, 'Нет домов');
  const ids = new Set();
  for (const c of cases) {
    assert(typeof c.id === 'string' && c.id.length > 0 && !ids.has(c.id), `Неверный или повторный дом ${c.id}`);
    ids.add(c.id);
    assert(typeof c.possible === 'boolean', `Нет boolean possible у ${c.id}`);
    assertPct(c.baseA, `${c.id}.baseA`);
    validateSide(c.rule, `${c.id}.rule`);
    validateSide(c.net, `${c.id}.net`);
    assert(Array.isArray(c.walls) && c.walls.length > 0, `Нет стен у ${c.id}`);
    const wallNums = new Set();
    for (const w of c.walls) {
      assert(Number.isInteger(w.wall) && w.wall >= 1 && !wallNums.has(w.wall), `Неверный номер стены ${w.wall}`);
      wallNums.add(w.wall);
      for (const k of ['old', 'rule', 'net']) {
        assert(typeof w[k] === 'string' && w[k].length > 0, `Нет PNG ${k} на стене ${w.wall}`);
      }
    }
  }
}

export function prepare(data) {
  verify(data);
  const { cases } = data;
  const all = cases.map((_, i) => i);
  const diffOk = all.filter((i) => cases[i].net.ok !== cases[i].rule.ok);
  const netWin = all.filter((i) => cases[i].net.ok && !cases[i].rule.ok);
  const ruleWin = all.filter((i) => cases[i].rule.ok && !cases[i].net.ok);
  const diffPick = all.filter(
    (i) => cases[i].net.index !== cases[i].rule.index || cases[i].net.action !== cases[i].rule.action
  );
  const bothFail = all.filter((i) => !cases[i].net.ok && !cases[i].rule.ok);

  const initial = diffOk[0] ?? diffPick.find(i => cases[i].net.ok) ?? diffPick[0] ?? all.find(i => cases[i].net.ok) ?? 0;

  const mean = (fn) => cases.reduce((acc, c) => acc + fn(c), 0) / cases.length;
  const summary = {
    total: cases.length,
    possible: cases.filter((c) => c.possible).length,
    ruleOk: cases.filter((c) => c.rule.ok).length,
    netOk: cases.filter((c) => c.net.ok).length,
    diffOk: diffOk.length,
    diffPick: diffPick.length,
    bothFail: bothFail.length,
    ruleMeanA: mean((c) => c.rule.a),
    netMeanA: mean((c) => c.net.a),
    ruleMeanExtra: mean((c) => c.rule.extra),
    netMeanExtra: mean((c) => c.net.extra),
  };

  return {
    cases,
    initial,
    summary,
    filters: {
      all,
      diff_ok: diffOk,
      net_win: netWin,
      rule_win: ruleWin,
      diff_pick: diffPick,
      both_fail: bothFail,
    },
  };
}

const PAGE_TEMPLATE = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Оценка риска до проверки · GF8.29</title>
<style>
:root{
 --paper:#f6f5f0; --ink:#142e36; --muted:#485e64; --rule:#ced9d6;
 --green:#096855; --mint:#e1f1ea; --orange:#944717; --sand:#fff1df;
}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--paper);font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1220px,96%);margin:auto;padding:16px 0 32px}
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
img{display:block;width:100%;height:clamp(175px,18vw,240px);object-fit:contain;background:white}
.values{border-top:1px solid var(--rule);padding:8px 12px;gap:8px;font-size:13.5px;flex-wrap:wrap;margin-top:auto}
.probs{border-top:1px dashed var(--rule);padding:7px 12px;display:flex;justify-content:space-between;gap:8px;font-size:13px;color:var(--muted);flex-wrap:wrap}
.note-line{padding:0 12px 9px;font-size:13px;color:var(--muted)}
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
<header><strong>ИТМО / GF8.29</strong><span>Правило и сеть MLP · 1 попытка с оценкой риска до проверки</span><a id="link">#дом/стена</a></header>
<h1>Выбор варианта +10 см за 1 попытку</h1>
<p>Задача — расширить все окна гостиных на 10 см. Правило и сеть сначала ищут варианты с минимумом правок в других комнатах. Каждый выбирает один вариант. Если проверка не пройдена, сохраняется исходник. Оба прогноза под чертежами даёт сеть до проверки.</p>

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
 <div class="values"><span>Оценка A <b id="oldA"></b></span><span class="small">До правок</span></div>
</figure>
<figure id="ruleCard">
 <figcaption><span>Правило</span><span class="badge" id="ruleBadge"></span></figcaption>
 <img alt="">
 <div class="values"><span>Оценка A <b id="ruleA"></b></span><span>Других окон <b id="ruleExtra"></b></span></div>
 <div class="probs"><span>Шанс пройти <b id="ruleProb"></b></span><span>Риск по декору <b id="ruleDecor"></b></span></div>
 <div class="note-line" id="ruleNote"></div>
</figure>
<figure id="netCard">
 <figcaption><span>Сеть MLP</span><span class="badge" id="netBadge"></span></figcaption>
 <img alt="">
 <div class="values"><span>Оценка A <b id="netA"></b></span><span>Других окон <b id="netExtra"></b></span></div>
 <div class="probs"><span>Шанс пройти <b id="netProb"></b></span><span>Риск по декору <b id="netDecor"></b></span></div>
 <div class="note-line" id="netNote"></div>
</figure>
</div>

<section>
<article>
<h2>Сводка по всем домам</h2>
<p class="small" id="summaryNote"></p>
<table id="summary" aria-label="Сводка по серии">
<thead><tr><th>Метод</th><th>Успех за 1 попытку</th><th>От решаемых</th><th>Средний A</th><th>Других окон в среднем</th></tr></thead>
<tbody></tbody>
</table>
</article>
</section>

<footer>Синтетические дома. Эксперимент GF8.29. Шанс пройти и риск отказа по составу декора — отдельные оценки сети MLP. Их сумма может отличаться от 100%. A — доля выполненных применимых рекомендаций. Инженерные нормы не проверялись.</footer>
</main>
<script id="payload" type="application/json">/*PAYLOAD*/</script>
<script>
'use strict';
const {cases,initial,summary,filters}=JSON.parse(document.getElementById('payload').textContent);
const get=id=>document.getElementById(id);
const filterEl=get('filter'),houseEl=get('house'),wallsEl=get('walls'),linkEl=get('link');
const filterLabels={
 all:'Все дома',
 diff_ok:'Разница в успехе',
 net_win:'Сеть прошла, правило нет',
 rule_win:'Правило прошло, сеть нет',
 diff_pick:'Разные варианты',
 both_fail:'Отказ обоих',
};
const pct=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:1})+'%';
const unitPct=x=>x===null?'—':pct(x*100);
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
  o.textContent=\`\${c.id} · правило \${c.rule.ok?'+':'−'} / сеть \${c.net.ok?'+':'−'}\`;
  houseEl.append(o);
 }
 if(!list.includes(curIdx)&&list.length>0){
  curIdx=list[0];
  curWall=pickWall(cases[curIdx]);
 }
 if(cases[curIdx])houseEl.value=cases[curIdx].id;
}

function renderSummary(){
 const p=summary.possible;
 get('summaryNote').textContent=
  \`Всего \${summary.total} домов · решаемых \${p} · разница в успехе у \${summary.diffOk} · разные варианты у \${summary.diffPick} · отказ обоих у \${summary.bothFail}.\`;
 const share=n=>p>0?pct((100*n)/p):'—';
 const body=get('summary').querySelector('tbody');
 body.replaceChildren();
 for(const r of [
  ['Правило',\`\${summary.ruleOk}/\${summary.total}\`,share(summary.ruleOk),pct(summary.ruleMeanA),summary.ruleMeanExtra.toLocaleString('ru-RU',{maximumFractionDigits:2})],
  ['Сеть MLP',\`\${summary.netOk}/\${summary.total}\`,share(summary.netOk),pct(summary.netMeanA),summary.netMeanExtra.toLocaleString('ru-RU',{maximumFractionDigits:2})],
 ]){
  const tr=document.createElement('tr');
  r.forEach((v,idx)=>{
   const el=document.createElement(idx===0?'th':'td');
   el.textContent=v;tr.append(el);
  });
  body.append(tr);
 }
}

function fillSide(prefix,side,imgB64,altText){
 const card=get(prefix+'Card'),badge=get(prefix+'Badge');
 card.className=side.ok?'is-ok':'is-fail';
 card.querySelector('img').src='data:image/png;base64,'+imgB64;
 card.querySelector('img').alt=altText;
 badge.className=side.ok?'badge b-ok':'badge b-fail';
 badge.textContent=side.index===-1?'Нет вариантов':side.ok?'Допущено':'Отказ';
 get(prefix+'A').textContent=pct(side.a);
 get(prefix+'Extra').textContent=String(side.extra);
 get(prefix+'Prob').textContent=unitPct(side.prob);
 get(prefix+'Decor').textContent=unitPct(side.decor);
 const action=side.action||(side.index===-1?'Вариант не выбран':'Обычный монтаж');
 get(prefix+'Note').textContent=side.ok
  ?action
  :(side.reason?\`\${action} — \${side.reason}\`:\`\${action} — откат к исходному дому\`);
}

function renderCase(){
 const c=cases[curIdx];
 if(!c)return;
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
  if(w.net!==w.rule)btn.className='changed';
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
 info.textContent=\`Дом \${c.id} · стена \${curWall} · правило \${c.rule.ok?'прошло':'отказ'}, сеть \${c.net.ok?'прошла':'отказ'}\`;
 meta.append(b,info);

 const oldImg=get('oldCard').querySelector('img');
 oldImg.src='data:image/png;base64,'+wallObj.old;
 oldImg.alt=\`Исходный дом · \${c.id} · стена \${curWall}\`;
 get('oldA').textContent=pct(c.baseA);

 fillSide('rule',c.rule,wallObj.rule,\`Правило · \${c.id} · стена \${curWall}\`);
 fillSide('net',c.net,wallObj.net,\`Сеть MLP · \${c.id} · стена \${curWall}\`);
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
  const root = 'outputs/gf829/';
  const tmp = `${root}index.${process.pid}.tmp`;
  const data = JSON.parse(readFileSync(`${root}gallery.json`, 'utf8'));
  writeFileSync(tmp, build(data), 'utf8');
  renameSync(tmp, `${root}index.html`);
}

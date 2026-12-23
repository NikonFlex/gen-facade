import assert from 'node:assert/strict';
import { renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const EPS = 1e-6;
const REASON_RU = Object.freeze({
  applied: 'потеря исходных деталей',
  outlets: 'меньше выпусков водостока',
  обзор: 'ухудшилась приватность',
  геометрия: 'нарушена геометрия',
  свет: 'снизилась освещённость',
});

function cleanPunct(text) {
  return String(text ?? '')
    .replaceAll(':', ' — ')
    .replaceAll(';', ',')
    .replace(/\s+/g, ' ')
    .trim();
}

function explain(reason) {
  if (!reason) return '';
  return cleanPunct(
    String(reason)
      .split(/[;,]+/)
      .map((s) => s.trim())
      .filter(Boolean)
      .map((s) => REASON_RU[s] ?? s)
      .join(', ')
  );
}

export function describe(repair) {
  if (!repair) return 'Обычный монтаж';
  const parts = [];
  const oldParts = [
    repair.spacing && 'Шаг реек или торцов',
    repair.boards && 'Сохранить число досок',
    repair.fold && 'Складные ставни',
  ].filter(Boolean);
  if (oldParts.length > 0) {
    const walls =
      Array.isArray(repair.walls) && repair.walls.length > 0
        ? ` · стены ${repair.walls.map((w) => w + 1).join(', ')}`
        : '';
    parts.push(oldParts.join(' и ') + walls);
  }
  if (repair.link) {
    const linkParts = [
      repair.link.shade && 'Подгонка ламелей и рольставней',
      repair.link.pilaster && 'Подгонка пилястр',
    ].filter(Boolean);
    if (linkParts.length === 0 && Array.isArray(repair.link.anchors) && repair.link.anchors.length > 0) {
      linkParts.push('Сохранение деталей при расширении окон');
    }
    const walls =
      Array.isArray(repair.link.walls) && repair.link.walls.length > 0
        ? ` · стены ${repair.link.walls.map((w) => w + 1).join(', ')}`
        : '';
    parts.push((linkParts.join(' и ') || 'Сохранение деталей при расширении окон') + walls);
  }
  return parts.join(' · ') || 'Обычный монтаж';
}

export function pickBestRow(rows) {
  let bestIdx = -1;
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i];
    if (!r || r.ok !== true) continue;
    if (bestIdx === -1) {
      bestIdx = i;
      continue;
    }
    const b = rows[bestIdx];
    if (r.cm !== b.cm) {
      if (r.cm > b.cm) bestIdx = i;
    } else if (r.a > b.a + EPS) {
      bestIdx = i;
    } else if (Math.abs(r.a - b.a) <= EPS && r.extra < b.extra) {
      bestIdx = i;
    }
  }
  return bestIdx >= 0 ? { idx: bestIdx, row: rows[bestIdx] } : null;
}

export function runStageBudget(rows, order, budget) {
  let probes = 0;
  for (const cm of [10, 5]) {
    const stageIndices = order.filter((i) => rows[i]?.cm === cm).slice(0, budget);
    for (const idx of stageIndices) {
      probes += 1;
      if (rows[idx]?.ok === true) {
        return { cm, s: 10 * cm, row: rows[idx], probes };
      }
    }
  }
  return { cm: 0, s: 0, row: null, probes };
}

function formatDecorItems(items) {
  if (!Array.isArray(items) || items.length === 0) return '';
  const out = [];
  const seen = new Set();
  for (const it of items) {
    let text = '';
    if (it && typeof it === 'object') {
      const name = it.label ? String(it.label).trim() : it.code != null ? `деталь ${it.code}` : 'деталь';
      const where = Number.isInteger(it.wall) ? `стена ${it.wall}` : '';
      text = where ? `${name} (${where})` : name;
    } else if (it !== null && it !== undefined) {
      text = String(it).trim();
    }
    text = cleanPunct(text);
    if (text && !seen.has(text)) {
      seen.add(text);
      out.push(text);
    }
  }
  return out.join(', ');
}

function summarizeStageFailure(doc, detailList, cm) {
  const reasons = new Set();
  const rows = doc.rows || [];
  const stageRows = [];
  for (let i = 0; i < rows.length; i++) {
    if (rows[i]?.cm === cm) stageRows.push({ idx: i, row: rows[i] });
  }

  if (stageRows.length > 0) {
    for (const { idx, row } of stageRows) {
      if (row.ok === true) continue;
      const d = Array.isArray(detailList) ? detailList[idx] : null;
      const base = explain(d?.reason || row.reason);
      const extraBits = [];
      const lostText = formatDecorItems(d?.lost);
      const addedText = formatDecorItems(d?.added);
      if (lostText) extraBits.push(`пропали ${lostText}`);
      if (addedText) extraBits.push(`добавились ${addedText}`);
      if (d?.geometry) extraBits.push(explain(d.geometry));
      const line = cleanPunct([base, ...extraBits].filter(Boolean).join(', '));
      if (line) reasons.add(line);
    }
    return [...reasons].slice(0, 3);
  }

  const stageBlocked = doc.stages?.[cm]?.blocked || {};
  for (const key of Object.keys(stageBlocked)) {
    const text = explain(key);
    if (text) reasons.add(text);
  }
  return [...reasons].slice(0, 3);
}

export function explainCase(doc, detailList, best) {
  const issues = [];
  const cm = best ? best.row.cm : 0;
  if (cm < 10) {
    const r10 = summarizeStageFailure(doc, detailList, 10);
    if (r10.length > 0) {
      issues.push(cleanPunct(`Расширение +10 см не прошло — ${r10.join(', ')}.`));
    } else {
      issues.push('Для +10 см допустимых групп окон не нашлось.');
    }
  }
  if (cm === 0) {
    const r5 = summarizeStageFailure(doc, detailList, 5);
    if (r5.length > 0) {
      issues.push(cleanPunct(`Резервный шаг +5 см также не прошёл — ${r5.join(', ')}.`));
    } else {
      issues.push('Для резервного шага +5 см допустимых вариантов не нашлось.');
    }
  }
  if (best && best.row.repair) {
    issues.push(cleanPunct(`Выбранный способ монтажа — ${describe(best.row.repair)}.`));
  }
  return issues;
}

export function galleryCase(item, doc, order, detailList, render, projectFor) {
  const { id, project } = item;
  const series = id.split('-')[0];
  const best = pickBestRow(doc.rows);
  const cm = best ? best.row.cm : 0;
  const status = cm === 10 ? 'full' : cm === 5 ? 'partial' : 'blocked';
  const nextProject = best ? projectFor(project, best.row) : project;
  const walls = render(id, project, nextProject).map(({ wall, old, best: img, changes }) => ({
    requested: changes.filter(x => x.living).length,
    related: changes.filter(x => !x.living).length,
    wall,
    old,
    best: best ? img : old,
  }));

  const budgets = {
    rule1: runStageBudget(doc.rows, order.rule, 1).cm,
    rule2: runStageBudget(doc.rows, order.rule, 2).cm,
    net1: runStageBudget(doc.rows, order.net, 1).cm,
    net2: runStageBudget(doc.rows, order.net, 2).cm,
  };

  return {
    id,
    series,
    status,
    cm,
    s: 10 * cm,
    baseA: doc.base?.a ?? 0,
    a: best ? best.row.a : (doc.base?.a ?? 0),
    extra: best ? best.row.extra : 0,
    label: best ? describe(best.row.repair) : 'Откат к исходному дому',
    budgets,
    issues: explainCase(doc, detailList, best),
    walls,
  };
}

function summarizeSeries(list) {
  const n = list.length;
  const mean = (fn) => (n ? list.reduce((acc, c) => acc + fn(c), 0) / n : 0);
  return {
    total: n,
    full: list.filter((c) => c.status === 'full').length,
    partial: list.filter((c) => c.status === 'partial').length,
    blocked: list.filter((c) => c.status === 'blocked').length,
    meanS: mean((c) => c.s),
    meanA: mean((c) => c.a),
    meanExtra: mean((c) => c.extra),
    rule1Full: list.filter((c) => c.budgets.rule1 === 10).length,
    rule1Any: list.filter((c) => c.budgets.rule1 > 0).length,
    rule2Full: list.filter((c) => c.budgets.rule2 === 10).length,
    rule2Any: list.filter((c) => c.budgets.rule2 > 0).length,
    net1Full: list.filter((c) => c.budgets.net1 === 10).length,
    net1Any: list.filter((c) => c.budgets.net1 > 0).length,
    net2Full: list.filter((c) => c.budgets.net2 === 10).length,
    net2Any: list.filter((c) => c.budgets.net2 > 0).length,
  };
}

export function prepare(data) {
  assert(data && Array.isArray(data.cases) && data.cases.length > 0, 'Нет домов');
  const sorted = [...data.cases].sort((a, b) => {
    const sa = a.series === '631' ? 0 : 1;
    const sb = b.series === '631' ? 0 : 1;
    if (sa !== sb) return sa - sb;
    return a.id.localeCompare(b.id);
  });

  const ids = new Set();
  for (const c of sorted) {
    assert(typeof c.id === 'string' && c.id.length > 0 && !ids.has(c.id), `Повторный дом: ${c.id}`);
    ids.add(c.id);
    assert(Array.isArray(c.walls) && c.walls.length > 0, `${c.id}: нет стен`);
    for (const w of c.walls) {
      assert(Number.isInteger(w.wall) && w.wall >= 1, `${c.id}: стена должна быть 1-based`);
    }
  }

  const initialIdx =
    sorted.findIndex((c) => c.series === '631' && c.status === 'partial') >= 0
      ? sorted.findIndex((c) => c.series === '631' && c.status === 'partial')
      : sorted.findIndex((c) => c.status === 'partial') >= 0
        ? sorted.findIndex((c) => c.status === 'partial')
        : 0;

  const list631 = sorted.filter((c) => c.series === '631');
  const list621 = sorted.filter((c) => c.series === '621');

  return {
    cases: sorted,
    initial: initialIdx,
    summary: {
      631: summarizeSeries(list631),
      621: summarizeSeries(list621),
      all: summarizeSeries(sorted),
    },
  };
}

const PAGE_TEMPLATE = `<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Окна гостиных +10 см и резерв +5 см · GF8.27</title>
<style>
:root{
 --paper:#f6f5f0; --ink:#142e36; --muted:#485e64; --rule:#ced9d6;
 --green:#096855; --mint:#e1f1ea; --orange:#944717; --sand:#fff1df;
}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--paper);font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
main{width:min(1160px,96%);margin:auto;padding:16px 0 32px}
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
label{flex:1;min-width:155px}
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
.b-full{background:var(--mint);color:var(--green)}
.b-partial{background:var(--sand);color:var(--orange)}
.b-blocked{background:#f8e2e2;color:#8e1e24}
.shift-note{padding:8px 13px;background:var(--sand);color:var(--orange);border-left:3px solid var(--orange);margin:0 0 12px;font-size:14px}
.pair,section{align-items:stretch}
figure,article{flex:1;min-width:0;margin:0}
figure{background:white;border:1px solid var(--rule);border-radius:12px;overflow:hidden;display:flex;flex-direction:column}
figcaption{background:#e8ede9;padding:9px 14px;font-weight:600}
#bestCard.is-full{border-color:var(--green)}
#bestCard.is-full figcaption{color:var(--green);background:var(--mint)}
#bestCard.is-partial{border-color:#d8a377}
#bestCard.is-partial figcaption{color:var(--orange);background:var(--sand)}
#bestCard.is-blocked{border-color:#d99a9d}
#bestCard.is-blocked figcaption{color:#8e1e24;background:#f8e2e2}
img{display:block;width:100%;height:clamp(190px,22vw,260px);object-fit:contain;background:white}
figure:first-child .values{margin-bottom:28px}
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
<header><strong>ИТМО / GF8.27</strong><span>96 домов (серии 631 и 621) · +10 см и резервный шаг +5 см</span><a id="link">#дом/стена</a></header>
<h1>Окна гостиных +10 см и резерв +5 см</h1>
<p>Для клиента выполняется полный просмотр вариантов +10 см, а при отсутствии решения — резервный шаг +5 см (S = 10 × см или 0 при откате). У +10 см ось окна не меняется. У +5 см центр окна смещается на 2,5 см из-за сетки краёв 5 см.</p>

<nav aria-label="Выбор серии, дома и стены">
<label>Серия<select id="series"></select></label>
<label>Статус<select id="filter"></select></label>
<label>Дом<select id="house"></select></label>
<div id="walls" role="group" aria-label="Стена фасада"></div>
</nav>

<div class="meta" id="caseMeta"></div>
<div class="shift-note" id="shiftNote" hidden>У прибавки +5 см центр окна неизбежно смещён на 2,5 см вправо или влево из-за сетки краёв 5 см (одностороннее расширение). У +10 см ось окна не меняется.</div>

<p id="wallNote"></p>
<div class="pair">
<figure id="oldCard">
 <figcaption><span>Исходный дом</span><span class="badge">База</span></figcaption>
 <img alt="">
 <div class="values"><span>Правила A <b id="oldA"></b></span><span class="small">До правок</span></div>
</figure>
<figure id="bestCard">
 <figcaption><span>Лучший вариант (полный просмотр)</span><b id="bestS"></b></figcaption>
 <img alt="">
 <div class="values"><span>Правила A <b id="bestA"></b></span><span>Окон вне гостиных <b id="bestExtra"></b></span></div>
 <div class="note-line" id="bestLabel"></div>
</figure>
</div>

<p class="small" id="budgetLine"></p>

<aside id="issues" hidden><strong>Разбор результата</strong><ul></ul></aside>

<section>
<article>
<h2>Сводка по сериям (полный просмотр)</h2>
<table id="summary" aria-label="Сводка по сериям">
<thead><tr><th>Серия</th><th>Полные (+10)</th><th>Частичные (+5)</th><th>Отказ (0)</th><th>Средний S</th></tr></thead>
<tbody></tbody>
</table>
</article>

<article>
<h2>Сеть MLP и правило при ограниченном числе проб</h2>
<p class="small">Сначала пробуем +10 см, при отказе переходим на +5 см.</p>
<table id="budgetsTable" aria-label="Сравнение по числу проб">
<thead><tr><th>Серия и метод</th><th>1 проба на шаг (+10 / всего)</th><th>2 пробы на шаг (+10 / всего)</th></tr></thead>
<tbody></tbody>
</table>
</article>
</section>

<footer>Синтетические дома. Исследовательский эксперимент GF8.27. У +5 см центр окна смещается на 2,5 см из-за сетки краёв 5 см. Инженерная пригодность и строительные нормы не проверялись.</footer>
</main>
<script id="payload" type="application/json">/*PAYLOAD*/</script>
<script>
'use strict';
const {cases,initial,summary}=JSON.parse(document.getElementById('payload').textContent);
const get=id=>document.getElementById(id);
const seriesEl=get('series'),filterEl=get('filter'),houseEl=get('house'),wallsEl=get('walls'),linkEl=get('link');
const statusLabels={full:'Полный (+10 см)',partial:'Частичный (+5 см)',blocked:'Отказ (0 см)'};
const pct=x=>x.toLocaleString('ru-RU',{maximumFractionDigits:1})+'%';
const route=(id,wall)=>'#'+encodeURIComponent(id)+'/'+wall;

let curIdx=initial;
let curWall=null;

function pickWall(c){
 const changed=c.walls.find(w=>w.requested>0)||c.walls.find(w=>w.best!==w.old);
 return changed?changed.wall:c.walls[0].wall;
}

function populateSelectors(){
 seriesEl.replaceChildren();
 for(const [val,txt] of [
  ['all',\`Все серии (\${summary.all.total})\`],
  ['631',\`Серия 631 · новая (\${summary['631'].total})\`],
  ['621',\`Серия 621 · контроль (\${summary['621'].total})\`],
 ]){
  const o=document.createElement('option');
  o.value=val;o.textContent=txt;seriesEl.append(o);
 }
 filterEl.replaceChildren();
 for(const [val,txt] of [
  ['all','Все результаты'],
  ['partial','Частичные (+5 см)'],
  ['full','Полные (+10 см)'],
  ['blocked','Отказ (0 см)'],
 ]){
  const o=document.createElement('option');
  o.value=val;o.textContent=txt;filterEl.append(o);
 }
}

function visibleIndices(){
 const s=seriesEl.value,f=filterEl.value;
 return cases.map((_,i)=>i).filter(i=>{
  const c=cases[i];
  if(s!=='all'&&c.series!==s)return false;
  if(f!=='all'&&c.status!==f)return false;
  return true;
 });
}

function populateHouses(){
 const list=visibleIndices();
 houseEl.replaceChildren();
 for(const i of list){
  const c=cases[i];
  const o=document.createElement('option');
  o.value=c.id;
  o.textContent=\`\${c.id} · +\${c.cm} см (S \${c.s}%)\`;
  houseEl.append(o);
 }
 if(!list.includes(curIdx)&&list.length>0){
  curIdx=list[0];
  curWall=pickWall(cases[curIdx]);
 }
 if(cases[curIdx])houseEl.value=cases[curIdx].id;
}

function renderSummary(){
 const body=get('summary').querySelector('tbody');
 body.replaceChildren();
 for(const [label,s] of [['631 (новая)',summary['631']],['621 (контроль)',summary['621']]]){
  const tr=document.createElement('tr');
  [label,\`\${s.full}/\${s.total}\`,\`\${s.partial}/\${s.total}\`,\`\${s.blocked}/\${s.total}\`,pct(s.meanS)].forEach((v,idx)=>{
   const el=document.createElement(idx===0?'th':'td');
   el.textContent=v;tr.append(el);
  });
  body.append(tr);
 }
 const bBody=get('budgetsTable').querySelector('tbody');
 bBody.replaceChildren();
 for(const [label,s] of [['631',summary['631']],['621',summary['621']]]){
  for(const [mName,b1f,b1a,b2f,b2a] of [
   [\`\${label} · Сеть MLP\`,s.net1Full,s.net1Any,s.net2Full,s.net2Any],
   [\`\${label} · Правило\`,s.rule1Full,s.rule1Any,s.rule2Full,s.rule2Any],
  ]){
   const tr=document.createElement('tr');
   [mName,\`\${b1f} / \${b1a}\`,\`\${b2f} / \${b2a}\`].forEach((v,idx)=>{
    const el=document.createElement(idx===0?'th':'td');
    el.textContent=v;tr.append(el);
   });
   bBody.append(tr);
  }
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

 wallsEl.replaceChildren();
 for(const w of c.walls){
  const btn=document.createElement('button');
  btn.type='button';
  btn.value=String(w.wall);
  btn.setAttribute('aria-pressed',String(w.wall===curWall));
  if(w.best!==w.old)btn.className='changed';
  btn.textContent=\`Стена \${w.wall}\`;
  btn.onclick=()=>{curWall=w.wall;renderCase();};
  wallsEl.append(btn);
 }

 get('wallNote').textContent=wallObj.requested+wallObj.related===0
  ? 'На этой стене ширина окон сохранена.'
  : 'На этой стене расширены окна гостиных — '+wallObj.requested+', окна других комнат — '+wallObj.related+'.';
 const meta=get('caseMeta');
 meta.replaceChildren();
 const badge=document.createElement('span');
 badge.className=\`badge b-\${c.status}\`;
 badge.textContent=statusLabels[c.status];
 const info=document.createElement('span');
 info.className='small';
 info.textContent=\`Дом \${c.id} (серия \${c.series}) · стена \${curWall} · прибавка +\${c.cm} см · других окон во всём доме \${c.extra}\`;
 meta.append(badge,info);

 get('shiftNote').hidden=c.cm!==5;

 const oldImg=get('oldCard').querySelector('img');
 oldImg.src='data:image/png;base64,'+wallObj.old;
 oldImg.alt=\`Исходный дом · \${c.id} · стена \${curWall}\`;
 get('oldA').textContent=pct(c.baseA);

 const bestCard=get('bestCard');
 bestCard.className=\`is-\${c.status}\`;
 const bestImg=bestCard.querySelector('img');
 bestImg.src='data:image/png;base64,'+wallObj.best;
 bestImg.alt=\`Лучший вариант · \${c.id} · стена \${curWall}\`;
 get('bestS').textContent=\`+\${c.cm} см · S \${c.s}%\`;
 get('bestA').textContent=pct(c.a);
 get('bestExtra').textContent=String(c.extra);
 get('bestLabel').textContent=c.label;

 get('budgetLine').textContent=
  \`Сначала пробуем +10 см, при отказе +5 см. Сеть MLP нашла +\${c.budgets.net1} см (1 проба на шаг) и +\${c.budgets.net2} см (2 пробы на шаг). Правило нашло +\${c.budgets.rule1} см (1 проба на шаг) и +\${c.budgets.rule2} см (2 пробы на шаг).\`;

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
 seriesEl.value='all';
 filterEl.value='all';
 populateHouses();
 renderCase();
 return true;
}

populateSelectors();
renderSummary();
if(!applyHash()){
 curWall=pickWall(cases[curIdx]);
 populateHouses();
 renderCase();
}

seriesEl.onchange=()=>{populateHouses();renderCase();};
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
  const { root, panel, projectFor } = await import('./run.mjs');
  const { render } = await import('../gf823/render.mjs');
  const { read } = await import('../gf88/scan.mjs');
  const { save } = await import('../gf82/run.mjs');

  const items = panel();
  assert.equal(items.length, 96);
  const orders = read(`${root}order.json`);
  const details = read(`${root}details.json`);
  const cases = items.map((item) => {
    const doc = read(`${root}test/${item.id}.json`);
    assert.equal(doc.id, item.id);
    assert.equal(doc.key, item.key);
    return galleryCase(item, doc, orders[item.id], details[item.id] || [], render, projectFor);
  });
  const payload = { cases };
  save(`${root}gallery.json`, payload);
  const tmp = `${root}index.${process.pid}.tmp`;
  writeFileSync(tmp, build(payload), 'utf8');
  renameSync(tmp, `${root}index.html`);
}

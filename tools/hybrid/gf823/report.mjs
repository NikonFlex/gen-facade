import {install} from '../gf821/install.mjs';
install();

const EPS = 1e-6;
const STATUSES = ['prior', 'gain', 'blocked'];

function fail(msg) {
 throw new Error(msg);
}

function mean(list, fn) {
 if (!list.length) return 0;
 return list.reduce((sum, x) => sum + fn(x), 0) / list.length;
}

function cleanText(raw) {
 return String(raw ?? '')
  .replace(/[:;]+/g, ' — ')
  .replace(/\bscreen\b/gi, 'проверка ограничений')
  .replace(/\bcheckGrid\b/gi, 'проверка сетки')
  .replace(/\bapplied\b/gi, 'состав деталей')
  .replace(/\boutlets\b/gi, 'выпуски водоотвода')
  .replace(/геометрия/gi, 'форма и размеры фасада')
  .replace(/обзор/gi, 'в спальни проходит больше лучей с улицы')
  .replace(/\bgf\d+\b/gi, 'прошлый расчёт')
  .replace(/\s+/g, ' ')
  .trim();
}

function addCount(map, key, amount = 1) {
 map[key] = (map[key] ?? 0) + amount;
}

function sortCounts(map) {
 return Object.fromEntries(Object.entries(map).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])));
}

function houseIssues(doc, evidence) {
 if (doc.status !== 'blocked') return [];
 const replayCounts = {};
 for (const [index,row] of doc.rows.entries()) {
  if (!row.ok && row.reason) {
   const note = evidence.get(doc.id+'/'+index);
   const label = cleanText(note ? row.reason.replace('геометрия',note)
    .replace('Изменился состав прежнего декора',note) : row.reason);
   if (label) addCount(replayCounts, label, 1);
  }
 }
 const blockedCounts = {};
 for (const [key, n] of Object.entries(doc.blocked ?? {})) {
  for (const part of key.split(';')) {
   const label = cleanText(part);
   if (label) addCount(blockedCounts, label, n);
  }
 }
 const out = [];
 const seen = new Set();
 for (const source of [replayCounts, blockedCounts]) {
  for (const [label] of Object.entries(source).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))) {
   if (seen.has(label)) continue;
   seen.add(label);
   out.push(label);
   if (out.length === 3) return out;
  }
 }
 return out;
}

function methodSummary(docs, key) {
 const list = docs.map(d => d[key]);
 return {
  s: mean(list, m => m.s),
  a: mean(list, m => m.a),
  full: list.filter(m => m.s >= 100 - EPS).length,
  width100: list.filter(m => m.width >= 100 - EPS).length,
  maxLoss: list.reduce((mx, m) => Math.max(mx, Number(m.loss ?? 0)), 0),
  extra: list.reduce((sum, m) => sum + Number(m.extra ?? 0), 0),
 };
}

export function buildReport(docs, gf822Map, renderFn, evidence=new Map()) {
 const status = {prior: 0, gain: 0, blocked: 0};
 const blockedByScreen = {};
 const blockedByReplay = {};
 let combinations = 0;
 let screenBlocked = 0;
 let attempts = 0;
 let rejectedAttempts = 0;
 let winnerExtra = 0;
 const cases = [];

 for (const doc of docs) {
  const id = doc?.id;
  if (!id || !STATUSES.includes(doc.status)) fail(`${id}: некорректный status ${String(doc?.status)}`);
  const prev = gf822Map.get(id);
  if (!prev) fail(`${id}: нет исходной строки GF8.22`);
  const prevWinner = prev.rows?.[prev.picks?.best];
  if (!prevWinner) fail(`${id}: нет победителя GF8.22`);
  if (doc.old?.hash !== prevWinner.hash) fail(`${id}: old.hash не совпадает с победителем GF8.22`);

  const blockedSum = Object.values(doc.blocked ?? {}).reduce((a, b) => a + b, 0);
  if (doc.total !== blockedSum + doc.rows.length) {
   fail(`${id}: несовпадение счётчика total (${doc.total} != ${blockedSum + doc.rows.length})`);
  }
  if (doc.status === 'prior' && doc.total !== 0) {
   fail(`${id}: для status=prior ожидается total=0, получено ${doc.total}`);
  }

  status[doc.status] += 1;
  combinations += doc.total;
  screenBlocked += blockedSum;
  attempts += doc.rows.length;
  winnerExtra += Number(doc.best?.extra ?? 0);

  for (const [reason, count] of Object.entries(doc.blocked ?? {})) {
   addCount(blockedByScreen, reason, count);
  }
  for (const row of doc.rows) {
   if (!row.ok) {
    rejectedAttempts += 1;
    addCount(blockedByReplay, row.reason || 'Неизвестный отказ', 1);
   }
  }

  cases.push({
   id,
   status: doc.status,
   old: {s: doc.old.s, a: doc.old.a},
   best: {s: doc.best.s, a: doc.best.a},
   loss: doc.best.loss,
   extra: doc.best.extra ?? 0,
   attempts: doc.rows.length,
   issues: houseIssues(doc, evidence),
   walls: renderFn(id, prev.project, doc.project),
  });
 }

 const results = {
  houses: docs.length,
  status,
  methods: {
   old: methodSummary(docs, 'old'),
   local: methodSummary(docs, 'local'),
   best: methodSummary(docs, 'best'),
  },
  totals: {
   combinations,
   screenBlocked,
   attempts,
   rejectedAttempts,
   winnerExtra,
  },
  blockedByScreen: sortCounts(blockedByScreen),
  blockedByReplay: sortCounts(blockedByReplay),
 };

 return {results, gallery: {cases}};
}

async function runCli() {
 const {mkdirSync, readFileSync, renameSync, writeFileSync} = await import('node:fs');
 const {resolve} = await import('node:path');
 const {render} = await import('./render.mjs');

 const rowsDir = process.env.GF823_ROWS || 'outputs/gf823/rows';
 const gf822Dir = process.env.GF822_ROWS || 'outputs/gf822/rows';
 const outDir = process.env.GF823_OUT || 'outputs/gf823';
 const count = Number(process.env.GF823_COUNT || 48);

 const docs = [];
 const gf822Map = new Map();
 for (let i = 1; i <= count; i++) {
  const id = `601-h${String(i).padStart(2, '0')}`;
  docs.push(JSON.parse(readFileSync(resolve(rowsDir, `${id}.json`), 'utf8')));
  gf822Map.set(id, JSON.parse(readFileSync(resolve(gf822Dir, `${id}.json`), 'utf8')));
 }

 const {measureFacade} = await import('../fresh/arch35/facade.mjs');
 const {generate} = await import('../fresh/synth/core.mjs');
 const {lib} = await import('../gf88/scan.mjs');
 const {expand} = await import('./catalogue.mjs');
 const details = JSON.parse(readFileSync(resolve(outDir,'details.json'),'utf8'));
 const evidence = new Map();
 for(const {id,index,lost,added} of details.rows){
  const describe = ({label,wall}) => label+' (стена '+wall+')';
  const names = new Set([...lost,...added].map(describe));
  evidence.set(id+'/'+index,'Изменился состав деталей — '+[...names].join(', '));
 }
 const counts = p => measureFacade(generate(lib,structuredClone(p.input)));
 const names = {corner:'отступ от угла',pier:'ширина простенка',aspect:'пропорции окна'};
 for(const doc of docs){
  const prior = gf822Map.get(doc.id).project;
  let before;
  for(const [index,row] of doc.rows.entries()){
   if(row.reason==='Изменился состав прежнего декора'&&!evidence.has(doc.id+'/'+index))
    fail('Нет диагностики декора для '+doc.id);
   if(!row.reason.includes('геометрия'))continue;
   before ??= counts(prior);
   const after = counts(expand(prior,row.changes));
   const errors = Object.keys(names).filter(k=>after[k][1]-after[k][0]>before[k][1]-before[k][0]);
   if(!errors.length)fail('Не подтверждено нарушение геометрии '+doc.id);
   evidence.set(doc.id+'/'+index,'Новые замечания — '+errors.map(k=>names[k]).join(', '));
  }
 }
 const {results, gallery} = buildReport(docs, gf822Map, render, evidence);
 mkdirSync(outDir, {recursive: true});
 for (const [name, data] of [
  ['results.json', results],
  ['gallery.json', gallery],
 ]) {
  const target = resolve(outDir, name);
  const tmp = `${target}.tmp`;
  writeFileSync(tmp, JSON.stringify(data, null, 2));
  renameSync(tmp, target);
 }
}

if (process.argv[1] && process.argv[1].endsWith('/report.mjs')) {
 const {resolve} = await import('node:path');
 const {fileURLToPath} = await import('node:url');
 if (resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch(err => {
   process.stderr.write(`${err?.stack ?? err}\n`);
   process.exit(1);
  });
 }
}

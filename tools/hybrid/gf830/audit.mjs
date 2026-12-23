import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-6;
export const DECOR_REASON = 'Изменился состав прежнего декора';
export const CATEGORIES = ['decor', 'light', 'privacy', 'geometry', 'other'];
const GEOM_CATS = new Set(['light', 'privacy', 'geometry']);
const LABEL_KEYS = ['ok', 'reason', 'a', 'hash', 'rays', 'loss', 'shadow', 'third', 'flags'];

const LIGHT_RE = /свет|тен[ьи]/i;
const PRIVACY_RE = /обзор|лучи|приват/i;
const GEOM_RE = /геометр/i;

export function classifyReason(reason) {
 assert(typeof reason === 'string', 'reason must be string');
 if (reason === DECOR_REASON) return 'decor';
 if (LIGHT_RE.test(reason)) return 'light';
 if (PRIVACY_RE.test(reason)) return 'privacy';
 if (GEOM_RE.test(reason)) return 'geometry';
 return 'other';
}

function assertFiniteNumber(v, label) {
 assert(typeof v === 'number' && Number.isFinite(v), `Non-finite number ${label}`);
}

function mountFlags(row) {
 const r = row?.repair;
 return [
  Boolean(r?.fold),
  Boolean(r?.boards),
  Boolean(r?.spacing),
  Boolean(r?.link?.shade),
  Boolean(r?.link?.pilaster),
 ];
}

function pickBestLogit(rest, logits) {
 if (!rest.length) return -1;
 let best = rest[0];
 for (let k = 1; k < rest.length; k++) {
  const idx = rest[k];
  if (logits[idx] > logits[best]) best = idx;
 }
 return best;
}

function pickRuleSecond(cat, first, rest, rows) {
 if (!rest.length) return -1;
 if (GEOM_CATS.has(cat)) {
  const baseChanges = rows[first].changes;
  const diff = rest.find(idx => !same(rows[idx].changes, baseChanges));
  return diff !== undefined ? diff : rest[0];
 }
 if (cat === 'decor') {
  const baseMount = mountFlags(rows[first]);
  const diff = rest.find(idx => !same(mountFlags(rows[idx]), baseMount));
  return diff !== undefined ? diff : rest[0];
 }
 return rest[0];
}

function verifyMenu(item, menuDoc, menuFn, enrichFn) {
 assert.equal(menuDoc.id, item.id, `menu id mismatch for ${item.id}`);
 assert.equal(menuDoc.key, item.key, `menu key mismatch for ${item.id}`);
 assert(!Object.hasOwn(menuDoc, 'base'), `${item.id}: leaked base in menuDoc`);
 assert(Array.isArray(menuDoc.rows), `${item.id}: menuDoc.rows must be array`);
 for (let i = 0; i < menuDoc.rows.length; i++) {
  const r = menuDoc.rows[i];
  for (const k of LABEL_KEYS) {
   assert(!Object.hasOwn(r, k), `${item.id}#${i}: leaked label ${k} in menuDoc`);
  }
  assert.equal(r.cm, 10, `${item.id}#${i}: expected cm=10`);
  assert(
   Array.isArray(r.shifts) && r.shifts.length === r.changes.length && r.shifts.every(x => x === 0),
   `${item.id}#${i}: invalid shifts`,
  );
 }
 assert.deepEqual(menuDoc, enrichFn(item, menuFn(item)), `${item.id}: enrich(item, menu(item)) mismatch`);
}

function verifyOrders(id, menuDoc, scores, order) {
 const rows = menuDoc.rows;
 const n = rows.length;
 assert(scores && typeof scores === 'object', `${id}: missing scores entry`);
 assert(order && typeof order === 'object', `${id}: missing order entry`);
 assert(Array.isArray(scores.blind) && scores.blind.length === n, `${id}: blind logits length mismatch`);
 scores.blind.forEach((v, i) => assertFiniteNumber(v, `${id}.blind[${i}]`));
 assert(scores.feedback && typeof scores.feedback === 'object', `${id}: missing feedback logits`);
 for (const cat of CATEGORIES) {
  const arr = scores.feedback[cat];
  assert(Array.isArray(arr) && arr.length === n, `${id}: feedback[${cat}] length mismatch`);
  arr.forEach((v, i) => assertFiniteNumber(v, `${id}.feedback.${cat}[${i}]`));
 }

 if (n === 0) {
  assert.equal(scores.first, -1, `${id}: expected scores.first=-1 on empty menu`);
  const second = Object.fromEntries(CATEGORIES.map(c => [c, {static: -1, rule: -1, blind: -1, feedback: -1}]));
  assert.deepEqual(order, {first: -1, second}, `${id}: empty order mismatch`);
  return;
 }

 for (let i = 0; i < n; i++) {
  assert(Number.isInteger(rows[i].extra) && rows[i].extra >= 0, `${id}#${i}: invalid extra`);
  assertFiniteNumber(rows[i].rule, `${id}#${i}: non-finite rule`);
 }
 const baseOrder = rows
  .map((_, i) => i)
  .sort((a, b) => rows[a].extra - rows[b].extra || rows[b].rule - rows[a].rule || a - b);
 const first = baseOrder[0];
 const rest = baseOrder.slice(1);
 assert.equal(scores.first, first, `${id}: scores.first mismatch`);

 const staticIdx = rest.length ? rest[0] : -1;
 const blindIdx = pickBestLogit(rest, scores.blind);
 const second = {};
 for (const cat of CATEGORIES) {
  second[cat] = {
   static: staticIdx,
   rule: pickRuleSecond(cat, first, rest, rows),
   blind: blindIdx,
   feedback: pickBestLogit(rest, scores.feedback[cat]),
  };
 }
 assert.deepEqual(order, {first, second}, `${id}: order mismatch`);
}

function verifyTestRows(item, menuDoc, testDoc) {
 assert.equal(testDoc.id, item.id, `test id mismatch for ${item.id}`);
 assert.equal(testDoc.key, item.key, `test key mismatch for ${item.id}`);
 assert.equal(testDoc.total, menuDoc.total, `${item.id}: total mismatch`);
 assert.equal(testDoc.geometries, menuDoc.geometries, `${item.id}: geometries mismatch`);
 assert.deepEqual(testDoc.blocked, menuDoc.blocked, `${item.id}: blocked mismatch`);
 assert(
  Array.isArray(testDoc.rows) && testDoc.rows.length === menuDoc.rows.length,
  `${item.id}: rows length mismatch`,
 );
 const {base} = testDoc;
 assert(
  base &&
   Number.isFinite(base.a) &&
   Number.isFinite(base.rays) &&
   typeof base.hash === 'string' &&
   base.hash.length > 0,
  `${item.id}: invalid base`,
 );

 for (let i = 0; i < testDoc.rows.length; i++) {
  const r = testDoc.rows[i];
  const m = menuDoc.rows[i];
  for (const k of Object.keys(m)) assert(same(r[k], m[k]), `${item.id}#${i}: menu field ${k} drifted`);
  assert(typeof r.ok === 'boolean', `${item.id}#${i}: non-boolean ok`);
  if (!r.ok) {
   assert(typeof r.reason === 'string' && r.reason.trim().length > 0, `${item.id}#${i}: empty failure reason`);
   continue;
  }
  assert.equal(r.reason, '', `${item.id}#${i}: ok row must have empty reason`);
  for (const k of ['loss', 'shadow', 'third']) {
   assert(Number.isFinite(r[k]) && r[k] <= EPS, `${item.id}#${i}: ${k} > EPS`);
  }
  assert(Number.isFinite(r.a) && r.a >= base.a - EPS, `${item.id}#${i}: quality A regression`);
  assert(Number.isFinite(r.rays) && r.rays <= base.rays + EPS, `${item.id}#${i}: privacy regression`);
  assert(typeof r.hash === 'string' && r.hash.length > 0 && r.hash !== base.hash, `${item.id}#${i}: invalid hash`);
  assert(
   Array.isArray(r.flags) &&
    r.flags.length === 12 &&
    r.flags.every((v, j) => typeof v === 'boolean' || (j >= 6 && v === null)),
   `${item.id}#${i}: invalid flags`,
  );
  const applicable = r.flags.filter(v => v !== null);
  const grade = (100 * applicable.filter(Boolean).length) / applicable.length;
  assert(Math.abs(grade - r.a) <= EPS, `${item.id}#${i}: incorrect grade`);
 }
}

export function auditHouse({item, menuDoc, testDoc, scores, order, menuFn, enrichFn, measureFn}) {
 assert(typeof menuFn === 'function', `${item.id}: menuFn is required`);
 assert(typeof enrichFn === 'function', `${item.id}: enrichFn is required`);
 assert(typeof measureFn === 'function', `${item.id}: measureFn is required`);
 verifyMenu(item, menuDoc, menuFn, enrichFn);
 verifyOrders(item.id, menuDoc, scores, order);
 verifyTestRows(item, menuDoc, testDoc);

 const chosen = [];
 if (order.first >= 0) {
  chosen.push(order.first);
  const firstRow = testDoc.rows[order.first];
  if (!firstRow.ok) {
   const cat = classifyReason(firstRow.reason);
   const branch = order.second[cat];
   for (const key of ['static', 'rule', 'blind', 'feedback']) {
    const idx = branch[key];
    if (idx >= 0 && !chosen.includes(idx)) chosen.push(idx);
   }
  }
 }

 if (chosen.length) {
  const cleanRows = chosen.map(i => structuredClone(menuDoc.rows[i]));
  const replayedDoc = measureFn(item, {...menuDoc, rows: cleanRows});
  assert.deepEqual(replayedDoc.base, testDoc.base, `${item.id}: replay base mismatch`);
  assert.equal(replayedDoc.rows.length, chosen.length, `${item.id}: replay rows length mismatch`);
  for (let k = 0; k < chosen.length; k++) {
   assert.deepEqual(replayedDoc.rows[k], testDoc.rows[chosen[k]], `${item.id}: replay row mismatch at ${chosen[k]}`);
  }
 }
 return {id: item.id, ok: true, replayed: chosen.length};
}

async function main() {
 const {panel, read, root, menu, enrich, measure} = await import('./run.mjs');
 const [stage, partArg = '0', totalArg = '1'] = process.argv.slice(2);
 assert.equal(stage, 'audit', `Unsupported stage: ${stage}`);
 const part = Number(partArg);
 const total = Number(totalArg);
 assert(
  Number.isInteger(total) && total >= 1 && Number.isInteger(part) && part >= 0 && part < total,
  'Invalid part/total',
 );

 const scoresAll = read(`${root}scores.json`);
 const orderAll = read(`${root}order.json`);
 const items = panel();
 for (let i = 0; i < items.length; i++) {
  if (i % total !== part) continue;
  const item = items[i];
  const menuDoc = read(`${root}menu/${item.id}.json`);
  const testDoc = read(`${root}test/${item.id}.json`);
  const res = auditHouse({
   item,
   menuDoc,
   testDoc,
   scores: scoresAll[item.id],
   order: orderAll[item.id],
   menuFn: menu,
   enrichFn: enrich,
   measureFn: measure,
  });
  console.log(JSON.stringify(res));
 }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
 await main();
}

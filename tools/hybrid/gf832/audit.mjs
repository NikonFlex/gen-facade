import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {bestOkIndex} from '../gf831/audit.mjs';

const EPS = 1e-6;
const DIFF_EPS = 1e-7;
const LABEL_KEYS = ['ok', 'reason', 'a', 'hash', 'rays', 'loss', 'shadow', 'third', 'flags'];
const ALLOWED_SHIFTS = new Set([-10, -5, 0, 5, 10]);
const ALLOWED_SILLS = new Set([0, 5, 10, 15, 20]);

function assertFiniteNumber(v, label) {
 assert(typeof v === 'number' && Number.isFinite(v), `Non-finite number ${label}`);
}

function assertProb(v, label) {
 assert(typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1, `Invalid prob ${label}`);
}

function takeUpTo2UntilOk(orderList, labeledRows) {
 const out = [];
 for (const idx of orderList) {
  out.push(idx);
  if (labeledRows[idx]?.ok === true || out.length === 2) break;
 }
 return out;
}

function verifyCleanMenu(menuDoc, item, tag) {
 assert(menuDoc && typeof menuDoc === 'object', `${tag}: invalid menuDoc`);
 assert.equal(menuDoc.id, item.id, `${tag}: id mismatch`);
 assert.equal(menuDoc.key, item.key, `${tag}: key mismatch`);
 assert(!Object.hasOwn(menuDoc, 'base'), `${tag}: leaked base in menuDoc`);
 assert(Array.isArray(menuDoc.rows), `${tag}: rows must be array`);
 for (let i = 0; i < menuDoc.rows.length; i++) {
  for (const k of LABEL_KEYS) {
   assert(!Object.hasOwn(menuDoc.rows[i], k), `${tag}#${i}: leaked label ${k}`);
  }
 }
}

function verifyScoresArray(scores, n, tag) {
 assert(Array.isArray(scores) && scores.length === n, `${tag}: scores length mismatch`);
 scores.forEach((s, i) => {
  assert(s && typeof s === 'object', `${tag}#${i}: score must be object`);
  assertProb(s.ok, `${tag}#${i}.ok`);
  assertProb(s.decor, `${tag}#${i}.decor`);
 });
}

function sortByNet(rows, scores) {
 return Array.from({length: rows.length}, (_, i) => i).sort(
  (a, b) => scores[b].ok - scores[a].ok || rows[b].rule - rows[a].rule || a - b,
 );
}

function verifyOrders(id, newMenuDoc, scores, order, controlScores, controlOrder) {
 const rows = newMenuDoc.rows;
 const n = rows.length;
 const {baseline} = newMenuDoc;
 assert(
  Number.isInteger(baseline) && baseline >= 0 && baseline <= n,
  `${id}: invalid baseline ${baseline} for ${n} rows`,
 );
 verifyScoresArray(scores, n, id);
 verifyScoresArray(controlScores, n, `${id}:control`);
 rows.forEach((r, i) => assertFiniteNumber(r.rule, `${id}#${i}.rule`));
 assert(order && typeof order === 'object', `${id}: missing order entry`);

 const byRule = (a, b) => rows[b].rule - rows[a].rule || a - b;
 const old = Array.from({length: baseline}, (_, i) => i).sort(byRule);
 const rule = Array.from({length: n}, (_, i) => i).sort(byRule);
 const net = sortByNet(rows, scores);
 assert.deepEqual(order, {old, rule, net}, `${id}: order mismatch`);

 assert(Array.isArray(controlOrder), `${id}: controlOrder must be array`);
 assert.deepEqual(controlOrder, sortByNet(rows, controlScores), `${id}: controlOrder mismatch`);
}

function verifyDocInvariants(item, menuDoc, testDoc, tag) {
 assert(testDoc && typeof testDoc === 'object', `${tag}: invalid testDoc`);
 assert.equal(testDoc.id, item.id, `${tag}: id mismatch`);
 assert.equal(testDoc.key, item.key, `${tag}: key mismatch`);
 for (const k of Object.keys(menuDoc)) {
  if (k === 'rows') continue;
  assert.deepEqual(testDoc[k], menuDoc[k], `${tag}: metadata ${k} mismatch`);
 }
 assert(
  Array.isArray(testDoc.rows) && testDoc.rows.length === menuDoc.rows.length,
  `${tag}: rows length mismatch`,
 );
 const {base} = testDoc;
 assert(
  base &&
   Number.isFinite(base.a) &&
   Number.isFinite(base.rays) &&
   typeof base.hash === 'string' &&
   base.hash.length > 0,
  `${tag}: invalid base`,
 );

 for (let i = 0; i < testDoc.rows.length; i++) {
  const r = testDoc.rows[i];
  const m = menuDoc.rows[i];
  for (const k of Object.keys(m)) {
   assert(same(r[k], m[k]), `${tag}#${i}: menu field ${k} drifted`);
  }
  assert(typeof r.ok === 'boolean', `${tag}#${i}: non-boolean ok`);
  if (!r.ok) {
   assert(typeof r.reason === 'string' && r.reason.trim().length > 0, `${tag}#${i}: empty failure reason`);
   continue;
  }
  assert.equal(r.reason, '', `${tag}#${i}: ok row must have empty reason`);
  for (const k of ['loss', 'shadow', 'third']) {
   assert(Number.isFinite(r[k]) && r[k] <= EPS, `${tag}#${i}: ${k} > EPS`);
  }
  assert(Number.isFinite(r.a) && r.a >= base.a - EPS, `${tag}#${i}: quality A regression`);
  assert(Number.isFinite(r.rays) && r.rays <= base.rays + EPS, `${tag}#${i}: privacy regression`);
  assert(typeof r.hash === 'string' && r.hash.length > 0 && r.hash !== base.hash, `${tag}#${i}: invalid hash`);
  assert(
   Array.isArray(r.flags) &&
    r.flags.length === 12 &&
    r.flags.every((v, j) => typeof v === 'boolean' || (j >= 6 && v === null)),
   `${tag}#${i}: invalid flags`,
  );
  const applicable = r.flags.filter(v => v !== null);
  const grade = (100 * applicable.filter(Boolean).length) / applicable.length;
  assert(Math.abs(grade - r.a) <= EPS, `${tag}#${i}: incorrect grade`);
 }
}

function livingWindows(project, findRoomFn) {
 const {rooms, level, fixed} = project.input;
 const set = new Set();
 for (let w = 0; w < fixed.length; w++) {
  for (let i = 0; i < fixed[w].length; i++) {
   const o = fixed[w][i];
   if (o.kind !== 'window') continue;
   if (findRoomFn(rooms, level, w, o)?.use === 'living') set.add(`${w}:${i}`);
  }
 }
 return set;
}

function verifyRowProjectDiff(baseProject, row, livingSet, projectForFn, findRoomFn, tag) {
 assert.equal(row.cm, 10, `${tag}: expected cm=10`);
 assert(Array.isArray(row.changes) && row.changes.length > 0, `${tag}: non-empty changes required`);
 const isAdjusted = row.adjust === true;
 if (isAdjusted) {
  assert(Array.isArray(row.shifts) && row.shifts.length === row.changes.length, `${tag}: shifts length mismatch`);
  assert(Array.isArray(row.sills) && row.sills.length === row.changes.length, `${tag}: sills length mismatch`);
 }

 const changeMap = new Map();
 for (let j = 0; j < row.changes.length; j++) {
  const [w, i] = row.changes[j];
  const key = `${w}:${i}`;
  assert(!changeMap.has(key), `${tag}: duplicate change ${key}`);
  const sh = isAdjusted ? row.shifts[j] : 0;
  const si = isAdjusted ? row.sills[j] : 0;
  assert(ALLOWED_SHIFTS.has(sh), `${tag}: invalid shift ${sh}`);
  assert(ALLOWED_SILLS.has(si), `${tag}: invalid sill ${si}`);
  changeMap.set(key, {sh, si});
 }
 assert(livingSet.size > 0, `${tag}: house has no living windows`);
 for (const key of livingSet) {
  assert(changeMap.has(key), `${tag}: living window ${key} missing`);
 }
 assert.equal(row.extra, changeMap.size - livingSet.size, `${tag}: extra mismatch`);

 const next = projectForFn(baseProject, row);
 assert(next && typeof next === 'object', `${tag}: invalid projectFor result`);
 for (const k of new Set([...Object.keys(baseProject), ...Object.keys(next)])) {
  if (k === 'input') continue;
  assert.deepEqual(next[k], baseProject[k], `${tag}: mutated top-level field ${k}`);
 }
 for (const k of new Set([...Object.keys(baseProject.input), ...Object.keys(next.input)])) {
  if (k === 'fixed' || k === 'gf824') continue;
  assert.deepEqual(next.input[k], baseProject.input[k], `${tag}: mutated input field ${k}`);
 }

 const {rooms, level} = baseProject.input;
 const baseFixed = baseProject.input.fixed;
 const nextFixed = next.input.fixed;
 assert.equal(nextFixed.length, baseFixed.length, `${tag}: wall count changed`);
 for (let w = 0; w < baseFixed.length; w++) {
  assert.equal(nextFixed[w].length, baseFixed[w].length, `${tag}: opening count changed on wall ${w}`);
  for (let i = 0; i < baseFixed[w].length; i++) {
   const was = baseFixed[w][i];
   const cur = nextFixed[w][i];
   const key = `${w}:${i}`;
   if (!changeMap.has(key)) {
    assert.deepEqual(cur, was, `${tag}: untouched opening ${key} changed`);
    continue;
   }
   const {sh, si} = changeMap.get(key);
   assert.equal(was.kind, 'window', `${tag}: ${key} is not window`);
   assert.equal(cur.kind, 'window', `${tag}: ${key} kind mutated`);
   assert(Math.abs(cur.width - was.width - 0.1) < DIFF_EPS, `${tag}: width delta mismatch at ${key}`);
   assert(Math.abs(cur.u - was.u - sh / 100) < DIFF_EPS, `${tag}: shift mismatch at ${key}`);
   assert(Math.abs(cur.b - was.b - si / 100) < DIFF_EPS, `${tag}: sill mismatch at ${key}`);
   assert(cur.t > cur.b + EPS, `${tag}: collapsed height at ${key}`);
   assert(cur.width * (cur.t - cur.b) >= was.width * (was.t - was.b) - DIFF_EPS, `${tag}: area decreased at ${key}`);
   assert.deepEqual(findRoomFn(rooms, level, w, cur), findRoomFn(rooms, level, w, was), `${tag}: room changed at ${key}`);
   assert.deepEqual({...cur, width: was.width, u: was.u, b: was.b}, was, `${tag}: protected fields changed at ${key}`);
  }
 }
}

function replaySubset(item, menuDoc, testDoc, indices, measureFn, tag) {
 if (!indices.length) return;
 const cleanRows = indices.map(i => structuredClone(menuDoc.rows[i]));
 const replayedDoc = measureFn(item, {...menuDoc, rows: cleanRows});
 assert.deepEqual(replayedDoc.base, testDoc.base, `${tag}: replay base mismatch`);
 assert.equal(replayedDoc.rows.length, indices.length, `${tag}: replay rows length mismatch`);
 for (let k = 0; k < indices.length; k++) {
  assert.deepEqual(replayedDoc.rows[k], testDoc.rows[indices[k]], `${tag}: replay row mismatch at ${indices[k]}`);
 }
}

export function auditHouse({
 item,
 oldDoc,
 newMenuDoc,
 newTestDoc,
 scores,
 order,
 controlScores,
 controlOrder,
 menuFn,
 enrichFn,
 propose32Fn,
 priorFn,
 measureFn,
 projectForFn,
 findRoomFn,
}) {
 assert(typeof menuFn === 'function', `${item.id}: menuFn is required`);
 assert(typeof enrichFn === 'function', `${item.id}: enrichFn is required`);
 assert(typeof propose32Fn === 'function', `${item.id}: propose32Fn is required`);
 assert(typeof priorFn === 'function', `${item.id}: priorFn is required`);
 assert(typeof measureFn === 'function', `${item.id}: measureFn is required`);
 assert(typeof projectForFn === 'function', `${item.id}: projectForFn is required`);
 assert(typeof findRoomFn === 'function', `${item.id}: findRoomFn is required`);

 const oldMenu = enrichFn(item, menuFn(item));
 verifyCleanMenu(oldMenu, item, `${item.id}:oldMenu`);
 verifyDocInvariants(item, oldMenu, oldDoc, `${item.id}:oldDoc`);

 verifyCleanMenu(newMenuDoc, item, `${item.id}:newMenu`);
 assert.deepEqual(newMenuDoc, propose32Fn(item, oldDoc), `${item.id}: propose32(item, oldDoc) mismatch`);
 verifyOrders(item.id, newMenuDoc, scores, order, controlScores, controlOrder);
 verifyDocInvariants(item, newMenuDoc, newTestDoc, `${item.id}:newTest`);
 assert.deepEqual(newTestDoc.base, oldDoc.base, `${item.id}: old and new base mismatch`);

 const addUnique = (arr, idx) => {
  if (Number.isInteger(idx) && idx >= 0 && !arr.includes(idx)) arr.push(idx);
 };

 const oldSeq2 = priorFn(oldMenu.rows, oldDoc.rows, 2);
 const priorOk = oldSeq2.length > 0 && oldDoc.rows[oldSeq2.at(-1)]?.ok === true;
 const oldChosen = [];
 for (const idx of oldSeq2) addUnique(oldChosen, idx);
 addUnique(oldChosen, bestOkIndex(oldDoc.rows));
 replaySubset(item, oldMenu, oldDoc, oldChosen, measureFn, `${item.id}:old`);

 const newChosen = [];
 if (!priorOk) {
  for (const list of [order.old, order.rule, order.net, controlOrder]) {
   for (const idx of takeUpTo2UntilOk(list, newTestDoc.rows)) addUnique(newChosen, idx);
  }
 }
 addUnique(newChosen, bestOkIndex(newTestDoc.rows));
 replaySubset(item, newMenuDoc, newTestDoc, newChosen, measureFn, `${item.id}:new`);

 if (newChosen.length) {
  const livingSet = livingWindows(item.project, findRoomFn);
  for (const idx of newChosen) {
   verifyRowProjectDiff(item.project, newMenuDoc.rows[idx], livingSet, projectForFn, findRoomFn, `${item.id}:new#${idx}`);
  }
 }

 return {id: item.id, ok: true, replayed: oldChosen.length + newChosen.length};
}

async function main() {
 const {root, panel, menu, enrich, measure, read, prior, projectFor, propose32} = await import('./run.mjs');
 const {findRoom} = await import('../gf5/geometry.mjs');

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
 const controlScoresAll = read(`${root}control/scores.json`);
 const controlOrderAll = read(`${root}control/order.json`);
 const items = panel();
 assert.equal(items.length, 48, `Expected 48 houses from panel(), got ${items.length}`);
 for (let i = 0; i < items.length; i++) {
  if (i % total !== part) continue;
  const item = items[i];
  const oldDoc = read(`${root}old/${item.id}.json`);
  const newMenuDoc = read(`${root}menu/${item.id}.json`);
  const newTestDoc = read(`${root}test/${item.id}.json`);
  const res = auditHouse({
   item,
   oldDoc,
   newMenuDoc,
   newTestDoc,
   scores: scoresAll[item.id],
   order: orderAll[item.id],
   controlScores: controlScoresAll[item.id],
   controlOrder: controlOrderAll[item.id],
   menuFn: menu,
   enrichFn: enrich,
   propose32Fn: propose32,
   priorFn: prior,
   measureFn: measure,
   projectForFn: projectFor,
   findRoomFn: findRoom,
  });
  console.log(JSON.stringify(res));
 }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
 await main();
}

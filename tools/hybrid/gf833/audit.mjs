import {
 each,
 enrich,
 firstPair,
 labels,
 masked,
 measure,
 menu,
 panel,
 projectFor,
 read,
 root,
 sample,
} from './data.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {findRoom} from '../gf5/geometry.mjs';

const EPS = 1e-6;
const DIFF_EPS = 1e-7;
const ALLOWED_SHIFTS = new Set([-10, -5, 0, 5, 10]);
const ALLOWED_SILLS = new Set([0, 5, 10, 15, 20]);

function assertFiniteNumber(v, label) {
 assert(typeof v === 'number' && Number.isFinite(v), `Non-finite number ${label}`);
}

function assertProb(v, label) {
 assert(typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1, `Invalid prob ${label}`);
}

function verifyBase(base, tag) {
 assert(
  base &&
   Number.isFinite(base.a) &&
   Number.isFinite(base.rays) &&
   typeof base.hash === 'string' &&
   base.hash.length > 0,
  `${tag}: invalid base`,
 );
}

function verifyCleanMenu(menuDoc, item, tag) {
 assert(menuDoc && typeof menuDoc === 'object', `${tag}: invalid menuDoc`);
 assert.equal(menuDoc.id, item.id, `${tag}: id mismatch`);
 assert.equal(menuDoc.key, item.key, `${tag}: key mismatch`);
 assert(!Object.hasOwn(menuDoc, 'base'), `${tag}: leaked base in menuDoc`);
 assert(Array.isArray(menuDoc.rows), `${tag}: rows must be array`);
 for (let i = 0; i < menuDoc.rows.length; i++) {
  const r = menuDoc.rows[i];
  for (const k of labels) {
   assert(!Object.hasOwn(r, k), `${tag}#${i}: leaked label ${k}`);
  }
  assert(r.features && typeof r.features === 'object', `${tag}#${i}: missing features`);
  for (const [fk, fv] of Object.entries(r.features)) {
   assertFiniteNumber(fv, `${tag}#${i}.features.${fk}`);
  }
 }
}

function verifyRowInvariants(r, m, base, tag) {
 for (const k of Object.keys(m)) {
  assert(same(r[k], m[k]), `${tag}: menu field ${k} drifted`);
 }
 assert(typeof r.ok === 'boolean', `${tag}: non-boolean ok`);
 if (!r.ok) {
  assert(typeof r.reason === 'string' && r.reason.trim().length > 0, `${tag}: empty failure reason`);
  return;
 }
 assert.equal(r.reason, '', `${tag}: ok row must have empty reason`);
 for (const k of ['loss', 'shadow', 'third']) {
  assert(Number.isFinite(r[k]) && r[k] <= EPS, `${tag}: ${k} > EPS`);
 }
 assert(Number.isFinite(r.a) && r.a >= base.a - EPS, `${tag}: quality A regression`);
 assert(Number.isFinite(r.rays) && r.rays <= base.rays + EPS, `${tag}: privacy regression`);
 assert(typeof r.hash === 'string' && r.hash.length > 0 && r.hash !== base.hash, `${tag}: invalid hash`);
 assert(
  Array.isArray(r.flags) &&
   r.flags.length === 12 &&
   r.flags.every((v, j) => typeof v === 'boolean' || (j >= 6 && v === null)),
  `${tag}: invalid flags`,
 );
 const applicable = r.flags.filter(v => v !== null);
 const grade = (100 * applicable.filter(Boolean).length) / applicable.length;
 assert(Math.abs(grade - r.a) <= EPS, `${tag}: incorrect grade`);
}

function verifyFirstDoc(item, oldMenu, first) {
 const tag = `${item.id}:first`;
 assert(first && typeof first === 'object', `${tag}: invalid first doc`);
 assert.equal(first.id, item.id, `${tag}: id mismatch`);
 assert.equal(first.key, item.key, `${tag}: key mismatch`);
 verifyBase(first.base, tag);
 assert(Array.isArray(first.indices), `${tag}: indices must be array`);
 assert(Array.isArray(first.rows) && first.rows.length === oldMenu.rows.length, `${tag}: rows length mismatch`);
 const idxSet = new Set(first.indices);
 assert.equal(idxSet.size, first.indices.length, `${tag}: duplicate indices`);
 for (let i = 0; i < first.rows.length; i++) {
  if (!idxSet.has(i)) {
   assert.equal(first.rows[i], null, `${tag}#${i}: expected null on unmeasured row`);
  } else {
   assert(first.rows[i] && typeof first.rows[i] === 'object', `${tag}#${i}: missing measured row`);
   verifyRowInvariants(first.rows[i], oldMenu.rows[i], first.base, `${tag}#${i}`);
  }
 }
}

function verifyOrders(id, doc, scores, order) {
 const rows = doc.rows;
 const n = rows.length;
 assert(scores && typeof scores === 'object', `${id}: missing scores object`);
 assert(order && typeof order === 'object', `${id}: missing order object`);
 rows.forEach((r, i) => assertFiniteNumber(r.rule, `${id}#${i}.rule`));

 const rule = Array.from({length: n}, (_, i) => i).sort((a, b) => rows[b].rule - rows[a].rule || a - b);
 const expected = {rule};

 for (const key of ['old', 'control', 'net']) {
  const arr = scores[key];
  assert(Array.isArray(arr) && arr.length === n, `${id}.${key}: scores length mismatch`);
  arr.forEach((s, i) => {
   assert(s && typeof s === 'object', `${id}.${key}#${i}: score must be object`);
   assertProb(s.ok, `${id}.${key}#${i}.ok`);
   assertProb(s.decor, `${id}.${key}#${i}.decor`);
  });
  expected[key] = Array.from({length: n}, (_, i) => i).sort(
   (a, b) => arr[b].ok - arr[a].ok || rows[b].rule - rows[a].rule || a - b,
  );
 }

 assert.deepEqual(order, expected, `${id}: order mismatch`);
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

function verifyRowWhitelist(baseProject, row, livingSet, projectForFn, findRoomFn, tag) {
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

 const nextProj = projectForFn(baseProject, row);
 assert(nextProj && typeof nextProj === 'object', `${tag}: invalid projectFor result`);
 for (const k of new Set([...Object.keys(baseProject), ...Object.keys(nextProj)])) {
  if (k === 'input') continue;
  assert.deepEqual(nextProj[k], baseProject[k], `${tag}: mutated top-level field ${k}`);
 }
 for (const k of new Set([...Object.keys(baseProject.input), ...Object.keys(nextProj.input)])) {
  if (k === 'fixed' || k === 'gf824') continue;
  assert.deepEqual(nextProj.input[k], baseProject.input[k], `${tag}: mutated input field ${k}`);
 }

 const {rooms, level} = baseProject.input;
 const baseFixed = baseProject.input.fixed;
 const nextFixed = nextProj.input.fixed;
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

export async function auditHouse(item, first, doc, next, order, scores, deps = {}) {
 const menuFn = deps.menu ?? menu;
 const enrichFn = deps.enrich ?? enrich;
 const firstPairFn = deps.firstPair ?? firstPair;
 const measureFn = deps.measure ?? measure;
 const projectForFn = deps.projectFor ?? projectFor;
 const findRoomFn = deps.findRoom ?? findRoom;
 const makeMenuFn = deps.makeMenu ?? (await import('./run.mjs')).makeMenu;

 const oldMenu = enrichFn(item, menuFn(item));
 verifyCleanMenu(oldMenu, item, `${item.id}:oldMenu`);
 const replayedFirst = firstPairFn(item, oldMenu, measureFn);
 assert.deepEqual(replayedFirst, first, `${item.id}: firstPair replay mismatch`);
 verifyFirstDoc(item, oldMenu, first);

 verifyCleanMenu(doc, item, `${item.id}:menu`);
 assert.deepEqual(doc, makeMenuFn(item, first), `${item.id}: makeMenu mismatch`);

 if (deps.controlMenu !== undefined) {
  verifyCleanMenu(deps.controlMenu, item, `${item.id}:controlMenu`);
  assert.deepEqual(
   deps.controlMenu,
   {...doc, rows: doc.rows.map(r => masked(r, 'control'))},
   `${item.id}: control/menu mismatch`,
  );
 }
 if (deps.oldMenu !== undefined) {
  verifyCleanMenu(deps.oldMenu, item, `${item.id}:oldMaskedMenu`);
  assert.deepEqual(
   deps.oldMenu,
   {...doc, rows: doc.rows.map(r => masked(r, 'old'))},
   `${item.id}: old/menu mismatch`,
  );
 }

 verifyOrders(item.id, doc, scores, order);

 assert(next && typeof next === 'object', `${item.id}: invalid test doc`);
 assert.equal(next.id, item.id, `${item.id}: test id mismatch`);
 assert.equal(next.key, item.key, `${item.id}: test key mismatch`);
 for (const k of Object.keys(doc)) {
  if (k === 'rows') continue;
  assert.deepEqual(next[k], doc[k], `${item.id}: test metadata ${k} mismatch`);
 }
 verifyBase(next.base, `${item.id}:test`);
 assert.deepEqual(next.base, first.base, `${item.id}: first and test base mismatch`);
 assert(Array.isArray(next.rows) && next.rows.length === doc.rows.length, `${item.id}: test rows length mismatch`);
 for (let i = 0; i < next.rows.length; i++) {
  verifyRowInvariants(next.rows[i], doc.rows[i], next.base, `${item.id}:test#${i}`);
 }

 const replayedNext = measureFn(item, structuredClone(doc));
 assert.deepEqual(replayedNext, next, `${item.id}: measure(item, doc) replay mismatch`);

 if (doc.rows.length) {
  const livingSet = livingWindows(item.project, findRoomFn);
  for (let i = 0; i < doc.rows.length; i++) {
   verifyRowWhitelist(item.project, doc.rows[i], livingSet, projectForFn, findRoomFn, `${item.id}:doc#${i}`);
  }
 }

 return {id: item.id, ok: true, replayed: first.indices.length + doc.rows.length};
}

async function main() {
 assert.equal(process.argv[2], 'audit', `Unsupported stage: ${process.argv[2]}`);
 assert.deepEqual(sample(), read(`${root}sample.json`), 'sample() does not match sample.json');

 const netScoresAll = read(`${root}scores.json`);
 const controlScoresAll = read(`${root}control/scores.json`);
 const oldScoresAll = read(`${root}old/scores.json`);
 const orderAll = read(`${root}order.json`);
 const {makeMenu} = await import('./run.mjs');

 await each(panel(), async item => {
  const id = item.id;
  const first = read(`${root}first/${id}.json`);
  const doc = read(`${root}menu/${id}.json`);
  const next = read(`${root}test/${id}.json`);
  const controlMenu = read(`${root}control/menu/${id}.json`);
  const oldMenu = read(`${root}old/menu/${id}.json`);
  const scores = {
   net: netScoresAll[id],
   control: controlScoresAll[id],
   old: oldScoresAll[id],
  };
  const res = await auditHouse(item, first, doc, next, orderAll[id], scores, {
   makeMenu,
   controlMenu,
   oldMenu,
  });
  return {ok: res.ok, replayed: res.replayed};
 });
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
 await main();
}

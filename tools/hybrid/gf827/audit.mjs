import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-6;
const LABEL_KEYS = ['ok', 'reason', 'a', 'hash', 'rays', 'loss', 'shadow', 'third', 'flags'];
const MENU_FIELDS = ['changes', 'shifts', 'extra', 'cm', 'repair', 'features', 'rule'];

function assertFiniteNumber(value, message) {
 assert(typeof value === 'number' && Number.isFinite(value), message);
}

function sortOrder(rows, values, label) {
 assert(Array.isArray(values) && values.length === rows.length, `${label}: length mismatch`);
 values.forEach((v, i) => assertFiniteNumber(v, `${label}[${i}]: non-finite value`));
 return rows
  .map((_, i) => i)
  .sort(
   (a, b) =>
    rows[b].cm - rows[a].cm ||
    rows[a].extra - rows[b].extra ||
    values[b] - values[a] ||
    a - b,
  );
}

function verifyStages(stages, id) {
 assert(stages && typeof stages === 'object' && !Array.isArray(stages), `${id}: invalid stages`);
 for (const key of ['10', '5']) {
  const st = stages[key];
  assert(st && typeof st === 'object', `${id}: missing stages[${key}]`);
  assert(Number.isInteger(st.total) && st.total >= 0, `${id}: invalid stages[${key}].total`);
  assert(Number.isInteger(st.geometries) && st.geometries >= 0, `${id}: invalid stages[${key}].geometries`);
  assert(st.blocked && typeof st.blocked === 'object' && !Array.isArray(st.blocked), `${id}: invalid stages[${key}].blocked`);
 }
}

function verifyRepair(repair, tag) {
 if (repair === null || repair === undefined) return;
 assert(typeof repair === 'object' && !Array.isArray(repair), `${tag}: repair must be object or null`);
 if (Object.hasOwn(repair, 'link') && repair.link !== undefined && repair.link !== null) {
  assert(typeof repair.link === 'object' && !Array.isArray(repair.link), `${tag}: repair.link must be plain object`);
 }
}

function verifyShifts(row, tag) {
 assert(row.cm === 10 || row.cm === 5, `${tag}: cm must be 10 or 5, got ${row.cm}`);
 assert(Array.isArray(row.changes) && row.changes.length > 0, `${tag}: non-empty changes required`);
 assert(Array.isArray(row.shifts) && row.shifts.length === row.changes.length, `${tag}: shifts length mismatch`);
 for (let j = 0; j < row.shifts.length; j++) {
  const s = row.shifts[j];
  if (row.cm === 10) {
   assert.equal(s, 0, `${tag}: shifts[${j}] must be 0 for +10 cm`);
  } else {
   assert(s === 1 || s === -1, `${tag}: shifts[${j}] must be ±1 for +5 cm, got ${s}`);
  }
 }
}

function verifyMenu(item, menuDoc, menuFn) {
 assert.equal(menuDoc.id, item.id, `menu id mismatch for ${item.id}`);
 assert.equal(menuDoc.key, item.key, `menu key mismatch for ${item.id}`);
 assert(!Object.hasOwn(menuDoc, 'base'), `${item.id}: leaked base in menuDoc`);
 verifyStages(menuDoc.stages, item.id);
 assert(Array.isArray(menuDoc.rows), `${item.id}: menuDoc.rows must be array`);
 for (let i = 0; i < menuDoc.rows.length; i++) {
  const r = menuDoc.rows[i];
  const tag = `${item.id}#${i}`;
  for (const k of LABEL_KEYS) {
   assert(!Object.hasOwn(r, k), `${tag}: leaked label ${k} in menuDoc`);
  }
  assertFiniteNumber(r.extra, `${tag}: non-finite extra`);
  assertFiniteNumber(r.rule, `${tag}: non-finite rule`);
  verifyShifts(r, tag);
  verifyRepair(r.repair, tag);
 }
 assert.deepEqual(menuDoc, menuFn(item), `${item.id}: menu(item) mismatch`);
}

function verifyOrders(id, menuDoc, scores, order) {
 const n = menuDoc.rows.length;
 assert(Array.isArray(scores) && scores.length === n, `${id}: scores length mismatch`);
 assert(order && typeof order === 'object', `${id}: missing order entry`);
 const expected = {
  rule: sortOrder(menuDoc.rows, menuDoc.rows.map(r => r.rule), `${id}:rule`),
  net: sortOrder(menuDoc.rows, scores, `${id}:net`),
 };
 assert.deepEqual(order, expected, `${id}: order mismatch`);
}

function livingWindows(project, findRoomFn) {
 const {rooms, level, fixed} = project.input;
 const set = new Set();
 for (let w = 0; w < fixed.length; w++) {
  for (let idx = 0; idx < fixed[w].length; idx++) {
   const o = fixed[w][idx];
   if (o.kind !== 'window') continue;
   if (findRoomFn(rooms, level, w, o)?.use === 'living') {
    set.add(`${w}:${idx}`);
   }
  }
 }
 return set;
}

function verifyLiveProject(baseProject, row, livingSet, projectForFn, tag) {
 const changeMap = new Map();
 for (let j = 0; j < row.changes.length; j++) {
  const [w, idx] = row.changes[j];
  const key = `${w}:${idx}`;
  assert(!changeMap.has(key), `${tag}: duplicate change ${key}`);
  changeMap.set(key, row.shifts[j]);
 }
 assert(livingSet.size > 0, `${tag}: house has no living windows`);
 for (const key of livingSet) {
  assert(changeMap.has(key), `${tag}: living window ${key} not in changes`);
 }
 assert.equal(row.extra, changeMap.size - livingSet.size, `${tag}: extra count mismatch`);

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

 const baseFixed = baseProject.input.fixed;
 const nextFixed = next.input.fixed;
 assert.equal(nextFixed.length, baseFixed.length, `${tag}: wall count changed`);
 const dw = row.cm / 100;
 for (let w = 0; w < baseFixed.length; w++) {
  assert.equal(nextFixed[w].length, baseFixed[w].length, `${tag}: opening count changed on wall ${w}`);
  for (let idx = 0; idx < baseFixed[w].length; idx++) {
   const baseO = baseFixed[w][idx];
   const nextO = nextFixed[w][idx];
   const key = `${w}:${idx}`;
   if (!changeMap.has(key)) {
    assert.deepEqual(nextO, baseO, `${tag}: untouched opening ${key} changed`);
    continue;
   }
   assert.equal(baseO.kind, 'window', `${tag}: changed opening ${key} is not a window`);
   assert.equal(nextO.kind, 'window', `${tag}: changed opening ${key} kind mutated`);
   const shift = changeMap.get(key);
   const du = row.cm === 5 ? 0.025 * shift : 0;
   assert(Math.abs(nextO.width - baseO.width - dw) <= EPS, `${tag}: width delta mismatch on ${key}`);
   assert(Math.abs(nextO.u - baseO.u - du) <= EPS, `${tag}: center u shift mismatch on ${key}`);
   assert.deepEqual({...nextO, width: baseO.width, u: baseO.u}, baseO, `${tag}: protected opening fields changed on ${key}`);
  }
 }
}

function verifyTestRows(item, menuDoc, testDoc, projectForFn, findRoomFn) {
 assert.equal(testDoc.id, item.id, `test id mismatch for ${item.id}`);
 assert.equal(testDoc.key, item.key, `test key mismatch for ${item.id}`);
 assert.deepEqual(testDoc.stages, menuDoc.stages, `${item.id}: stages mismatch`);
 assert(
  Array.isArray(testDoc.rows) && testDoc.rows.length === menuDoc.rows.length,
  `${item.id}: test rows length mismatch`,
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

 const livingSet = livingWindows(item.project, findRoomFn);
 for (let i = 0; i < testDoc.rows.length; i++) {
  const r = testDoc.rows[i];
  const m = menuDoc.rows[i];
  const tag = `${item.id}#${i}`;
  for (const k of MENU_FIELDS) {
   assert(same(r[k], m[k]), `${tag}: menu field ${k} drifted`);
  }
  assert(typeof r.ok === 'boolean', `${tag}: non-boolean ok`);
  if (!r.ok) {
   assert(typeof r.reason === 'string' && r.reason.trim().length > 0, `${tag}: empty failure reason`);
   continue;
  }
  assert.equal(r.reason, '', `${tag}: ok row must have empty reason`);
  assertFiniteNumber(r.loss, `${tag}: non-finite loss`);
  assert(r.loss <= EPS, `${tag}: light loss ${r.loss}`);
  assertFiniteNumber(r.shadow, `${tag}: non-finite shadow`);
  assert(r.shadow <= EPS, `${tag}: shadow loss ${r.shadow}`);
  assertFiniteNumber(r.third, `${tag}: non-finite third`);
  assert(r.third <= EPS, `${tag}: third shadow loss ${r.third}`);
  assertFiniteNumber(r.rays, `${tag}: non-finite rays`);
  assert(r.rays <= base.rays, `${tag}: privacy regression ${r.rays} > ${base.rays}`);
  assertFiniteNumber(r.a, `${tag}: non-finite quality A`);
  assert(r.a >= base.a - EPS, `${tag}: quality A regression ${r.a} < ${base.a}`);
  assert(
   typeof r.hash === 'string' && r.hash.length > 0 && r.hash !== base.hash,
   `${tag}: invalid or unchanged hash`,
  );
  verifyLiveProject(item.project, r, livingSet, projectForFn, tag);
 }
}

export function auditHouse({item, menuDoc, testDoc, scores, order, menuFn, measureFn, projectForFn, findRoomFn}) {
 assert(typeof menuFn === 'function', `${item.id}: menuFn is required`);
 assert(typeof measureFn === 'function', `${item.id}: measureFn is required`);
 assert(typeof projectForFn === 'function', `${item.id}: projectForFn is required`);
 assert(typeof findRoomFn === 'function', `${item.id}: findRoomFn is required`);
 verifyMenu(item, menuDoc, menuFn);
 verifyOrders(item.id, menuDoc, scores, order);
 verifyTestRows(item, menuDoc, testDoc, projectForFn, findRoomFn);
 const hasFull = testDoc.rows.some(r => r.ok === true && r.cm === 10);
 const hasPartial = testDoc.rows.some(r => r.ok === true && r.cm === 5);
 const replayed = hasPartial && !hasFull;
 if (replayed) {
  assert.deepEqual(measureFn(item, structuredClone(menuDoc)), testDoc, `${item.id}: measure replay mismatch`);
 }
 return {id: item.id, ok: true, replayed, rows: menuDoc.rows.length};
}

async function main() {
 const {measure, menu, panel, projectFor, root} = await import('./run.mjs');
 const {findRoom} = await import('../gf5/geometry.mjs');
 const [stage, partArg = '0', totalArg = '1'] = process.argv.slice(2);
 assert.equal(stage, 'audit', `Unsupported stage: ${stage}`);
 const part = Number(partArg);
 const total = Number(totalArg);
 assert(
  Number.isInteger(total) && total >= 1 && Number.isInteger(part) && part >= 0 && part < total,
  'Invalid part/total',
 );

 const scoresAll = JSON.parse(readFileSync(`${root}scores.json`, 'utf8'));
 const orderAll = JSON.parse(readFileSync(`${root}order.json`, 'utf8'));
 const items = panel();
 assert.equal(items.length, 96, `Expected 96 houses from panel(), got ${items.length}`);
 for (let i = 0; i < items.length; i++) {
  if (i % total !== part) continue;
  const item = items[i];
  const menuDoc = JSON.parse(readFileSync(`${root}menu/${item.id}.json`, 'utf8'));
  const testDoc = JSON.parse(readFileSync(`${root}test/${item.id}.json`, 'utf8'));
  const res = auditHouse({
   item,
   menuDoc,
   testDoc,
   scores: scoresAll[item.id],
   order: orderAll[item.id],
   menuFn: menu,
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

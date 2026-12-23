import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-6;
const LABEL_KEYS = ['ok', 'reason', 'a', 'hash', 'rays', 'loss', 'shadow', 'third', 'flags'];
const MENU_FIELDS = ['changes', 'extra', 'repair', 'features', 'rule'];

function assertFiniteNumber(value, message) {
 assert(typeof value === 'number' && Number.isFinite(value), message);
}

function sortByScore(values, label) {
 assert(Array.isArray(values), `${label}: expected array`);
 values.forEach((v, i) => assertFiniteNumber(v, `${label}[${i}]: non-finite value`));
 return values.map((_, i) => i).sort((a, b) => values[b] - values[a] || a - b);
}

function sortByExtraThenScore(extras, values, label) {
 assert(Array.isArray(extras) && Array.isArray(values) && extras.length === values.length, `${label}: length mismatch`);
 extras.forEach((e, i) => assertFiniteNumber(e, `${label}[${i}].extra: non-finite value`));
 values.forEach((v, i) => assertFiniteNumber(v, `${label}[${i}]: non-finite value`));
 return values
  .map((_, i) => i)
  .sort((a, b) => extras[a] - extras[b] || values[b] - values[a] || a - b);
}

function verifyRepair(repair, tag) {
 if (repair === null || repair === undefined) return;
 assert(typeof repair === 'object' && !Array.isArray(repair), `${tag}: repair must be object or null`);
 if (Object.hasOwn(repair, 'link') && repair.link !== undefined && repair.link !== null) {
  assert(typeof repair.link === 'object' && !Array.isArray(repair.link), `${tag}: repair.link must be plain object`);
 }
}

function verifyMenu(item, menuDoc, menuFn) {
 assert.equal(menuDoc.id, item.id, `menu id mismatch for ${item.id}`);
 assert.equal(menuDoc.key, item.key, `menu key mismatch for ${item.id}`);
 assert(!Object.hasOwn(menuDoc, 'base'), `${item.id}: leaked base in menuDoc`);
 assert(Array.isArray(menuDoc.rows), `${item.id}: menuDoc.rows must be array`);
 for (let i = 0; i < menuDoc.rows.length; i++) {
  const r = menuDoc.rows[i];
  for (const k of LABEL_KEYS) {
   assert(!Object.hasOwn(r, k), `${item.id}#${i}: leaked label ${k} in menuDoc`);
  }
  verifyRepair(r.repair, `${item.id}#${i}`);
 }
 assert.deepEqual(menuDoc, menuFn(item), `${item.id}: menu(item) mismatch`);
}

function verifyOrders(id, menuDoc, scores, order) {
 const n = menuDoc.rows.length;
 assert(Array.isArray(scores) && scores.length === n, `${id}: scores length mismatch`);
 assert(order && typeof order === 'object', `${id}: missing order entry`);
 const extras = menuDoc.rows.map(r => r.extra);
 const rules = menuDoc.rows.map(r => r.rule);
 const expected = {
  direct: Array.from({length: n}, (_, i) => i),
  rule: sortByExtraThenScore(extras, rules, `${id}:rule`),
  net: sortByExtraThenScore(extras, scores, `${id}:net`),
  raw: sortByScore(scores, `${id}:raw`),
 };
 assert.deepEqual(order, expected, `${id}: order mismatch`);
}

function verifyTestRows(item, menuDoc, testDoc) {
 assert.equal(testDoc.id, item.id, `test id mismatch for ${item.id}`);
 assert.equal(testDoc.key, item.key, `test key mismatch for ${item.id}`);
 assert.equal(testDoc.total, menuDoc.total, `${item.id}: total mismatch`);
 assert.equal(testDoc.geometries, menuDoc.geometries, `${item.id}: geometries mismatch`);
 assert.deepEqual(testDoc.blocked, menuDoc.blocked, `${item.id}: blocked mismatch`);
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

 for (let i = 0; i < testDoc.rows.length; i++) {
  const r = testDoc.rows[i];
  const m = menuDoc.rows[i];
  for (const k of MENU_FIELDS) {
   assert(same(r[k], m[k]), `${item.id}#${i}: menu field ${k} drifted`);
  }
  assert(typeof r.ok === 'boolean', `${item.id}#${i}: non-boolean ok`);
  if (!r.ok) {
   assert(typeof r.reason === 'string' && r.reason.trim().length > 0, `${item.id}#${i}: empty failure reason`);
   continue;
  }
  assert.equal(r.reason, '', `${item.id}#${i}: ok row must have empty reason`);
  assertFiniteNumber(r.loss, `${item.id}#${i}: non-finite loss`);
  assert(r.loss <= EPS, `${item.id}#${i}: light loss ${r.loss}`);
  assertFiniteNumber(r.shadow, `${item.id}#${i}: non-finite shadow`);
  assert(r.shadow <= EPS, `${item.id}#${i}: shadow loss ${r.shadow}`);
  assertFiniteNumber(r.third, `${item.id}#${i}: non-finite third`);
  assert(r.third <= EPS, `${item.id}#${i}: third shadow loss ${r.third}`);
  assertFiniteNumber(r.rays, `${item.id}#${i}: non-finite rays`);
  assert(r.rays <= base.rays, `${item.id}#${i}: privacy regression ${r.rays} > ${base.rays}`);
  assertFiniteNumber(r.a, `${item.id}#${i}: non-finite quality A`);
  assert(r.a >= base.a - EPS, `${item.id}#${i}: quality A regression ${r.a} < ${base.a}`);
  assert(
   typeof r.hash === 'string' && r.hash.length > 0 && r.hash !== base.hash,
   `${item.id}#${i}: invalid or unchanged hash`,
  );
 }
}

export function auditHouse({item, menuDoc, testDoc, scores, order, menuFn, measureFn}) {
 assert(typeof menuFn === 'function', `${item.id}: menuFn is required`);
 assert(typeof measureFn === 'function', `${item.id}: measureFn is required`);
 verifyMenu(item, menuDoc, menuFn);
 verifyOrders(item.id, menuDoc, scores, order);
 verifyTestRows(item, menuDoc, testDoc);
 const replayed = testDoc.rows.some(r => r.ok === true);
 if (replayed) {
  assert.deepEqual(measureFn(item, menuDoc), testDoc, `${item.id}: measure replay mismatch`);
 }
 return {id: item.id, ok: true, replayed, rows: menuDoc.rows.length};
}

async function main() {
 const {measure, menu, panel, root} = await import('./run.mjs');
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
 const items = panel(false);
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
  });
  console.log(JSON.stringify(res));
 }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
 await main();
}

import {panel, menu, enrich, measure, read, root} from './data.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-6;
const LABEL_KEYS = ['ok', 'reason', 'a', 'hash', 'rays', 'loss', 'shadow', 'third', 'flags'];

function assertProb(v, label) {
  assert(typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1, `Invalid prob ${label}`);
}

function sortOrder(rows, values) {
  return rows
    .map((_, i) => i)
    .sort((a, b) => rows[a].extra - rows[b].extra || values[b] - values[a] || a - b);
}

function verifyMenu(item, menuDoc, menuFn, enrichFn) {
  assert.equal(menuDoc.id, item.id, `menu id mismatch for ${item.id}`);
  assert.equal(menuDoc.key, item.key, `menu key mismatch for ${item.id}`);
  assert(!Object.hasOwn(menuDoc, 'base'), `${item.id}: leaked base in menuDoc`);
  assert(Array.isArray(menuDoc.rows), `${item.id}: menuDoc.rows must be array`);
  for (let i = 0; i < menuDoc.rows.length; i++) {
    for (const k of LABEL_KEYS) {
      assert(!Object.hasOwn(menuDoc.rows[i], k), `${item.id}#${i}: leaked label ${k} in menuDoc`);
    }
  }
  assert.deepEqual(menuDoc, enrichFn(item, menuFn(item)), `${item.id}: enrich(item, menu(item)) mismatch`);
}

function verifyOrders(id, menuDoc, scores, order) {
  const n = menuDoc.rows.length;
  assert(Array.isArray(scores) && scores.length === n, `${id}: scores length mismatch`);
  scores.forEach((s, i) => {
    assert(s && typeof s === 'object', `${id}#${i}: score must be object`);
    assertProb(s.ok, `${id}#${i}.ok`);
    assertProb(s.decor, `${id}#${i}.decor`);
  });
  const ruleVals = menuDoc.rows.map((r, i) => {
    assert(typeof r.rule === 'number' && Number.isFinite(r.rule), `${id}#${i}: non-finite rule`);
    assert(Number.isInteger(r.extra) && r.extra >= 0, `${id}#${i}: invalid extra`);
    return r.rule;
  });
  const expected = {
    rule: sortOrder(menuDoc.rows, ruleVals),
    net: sortOrder(menuDoc.rows, scores.map(s => s.ok)),
  };
  assert.deepEqual(order, expected, `${id}: order mismatch`);
}

function verifyTestRows(item, menuDoc, testDoc) {
  assert.equal(testDoc.id, item.id, `test id mismatch for ${item.id}`);
  assert.equal(testDoc.key, item.key, `test key mismatch for ${item.id}`);
  assert.equal(testDoc.total, menuDoc.total, `${item.id}: total mismatch`);
  assert.equal(testDoc.geometries, menuDoc.geometries, `${item.id}: geometries mismatch`);
  assert.deepEqual(testDoc.blocked, menuDoc.blocked, `${item.id}: blocked mismatch`);
  assert(Array.isArray(testDoc.rows) && testDoc.rows.length === menuDoc.rows.length, `${item.id}: rows length mismatch`);
  const {base} = testDoc;
  assert(base && Number.isFinite(base.a) && Number.isFinite(base.rays) && typeof base.hash === 'string' && base.hash.length > 0, `${item.id}: invalid base`);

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
    assert(Array.isArray(r.flags) && r.flags.length === 12 &&
      r.flags.every((v, j) => typeof v === 'boolean' || (j >= 6 && v === null)), `${item.id}#${i}: invalid flags`);
    const applicable = r.flags.filter(v => v !== null);
    const grade = 100 * applicable.filter(Boolean).length / applicable.length;
    assert(Math.abs(grade - r.a) <= EPS, `${item.id}#${i}: incorrect grade`);
  }
}

export function auditHouse({item, menuDoc, testDoc, scores, order, menuFn = menu, enrichFn = enrich, measureFn = measure}) {
  verifyMenu(item, menuDoc, menuFn, enrichFn);
  verifyOrders(item.id, menuDoc, scores, order);
  verifyTestRows(item, menuDoc, testDoc);
  const top1 = [...new Set([order.rule[0], order.net[0]].filter(i => Number.isInteger(i)))];
  if (top1.length) {
    const cleanRows = top1.map(i => structuredClone(menuDoc.rows[i]));
    const replayedDoc = measureFn(item, {...menuDoc, rows: cleanRows});
    assert.deepEqual(replayedDoc.base, testDoc.base, `${item.id}: replay base mismatch`);
    assert.equal(replayedDoc.rows.length, top1.length, `${item.id}: replay rows length mismatch`);
    for (let k = 0; k < top1.length; k++) {
      assert.deepEqual(replayedDoc.rows[k], testDoc.rows[top1[k]], `${item.id}: replay row mismatch at ${top1[k]}`);
    }
  }
  return {id: item.id, ok: true, replayed: top1.length};
}

function main() {
  const [stage, partArg = '0', totalArg = '1'] = process.argv.slice(2);
  assert.equal(stage, 'audit', `Unsupported stage: ${stage}`);
  const part = Number(partArg);
  const total = Number(totalArg);
  assert(Number.isInteger(total) && total >= 1 && Number.isInteger(part) && part >= 0 && part < total, 'Invalid part/total');

  const scoresAll = read(`${root}scores.json`);
  const orderAll = read(`${root}order.json`);
  const items = panel();
  for (let i = 0; i < items.length; i++) {
    if (i % total !== part) continue;
    const item = items[i];
    const menuDoc = read(`${root}menu/${item.id}.json`);
    const testDoc = read(`${root}test/${item.id}.json`);
    const res = auditHouse({item, menuDoc, testDoc, scores: scoresAll[item.id], order: orderAll[item.id]});
    console.log(JSON.stringify(res));
  }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  main();
}

import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {findRoom, roundMeters} from '../gf5/geometry.mjs';

const EPS = 1e-6;
const DELTA = 0.1;
const STATUSES = new Set(['prior', 'gain', 'blocked']);

function livingInfo(project) {
  const {fixed, rooms, level} = project.input;
  const livingWalls = new Set();
  const livingWindows = new Set();
  for (let w = 0; w < fixed.length; w++) {
    for (let i = 0; i < fixed[w].length; i++) {
      const o = fixed[w][i];
      if (o.kind !== 'window') continue;
      if (findRoom(rooms, level, w, o).use === 'living') {
        livingWalls.add(w);
        livingWindows.add(`${w}:${i}`);
      }
    }
  }
  assert(livingWindows.size > 0, 'No living windows found in base project');
  return {livingWalls, livingWindows};
}

function verifyRowMeta(row, fixed, {livingWalls, livingWindows}, id, idx) {
  assert(typeof row?.ok === 'boolean', `${id}#${idx}: non-boolean ok`);
  assert(typeof row.remote === 'boolean', `${id}#${idx}: non-boolean remote`);
  assert(Number.isInteger(row.extra) && row.extra >= 0, `${id}#${idx}: invalid extra`);
  assert(Array.isArray(row.changes), `${id}#${idx}: missing changes`);
  const seen = new Set();
  let extra = 0;
  let remote = false;
  for (const pair of row.changes) {
    assert(Array.isArray(pair) && pair.length === 2, `${id}#${idx}: invalid change tuple`);
    const [w, i] = pair;
    const key = `${w}:${i}`;
    assert(!seen.has(key), `${id}#${idx}: duplicate change ${key}`);
    seen.add(key);
    assert(fixed[w]?.[i]?.kind === 'window', `${id}#${idx}: non-window change ${key}`);
    if (!livingWindows.has(key)) extra += 1;
    if (!livingWalls.has(w)) remote = true;
  }
  for (const key of livingWindows) {
    assert(seen.has(key), `${id}#${idx}: missing mandatory living window ${key}`);
  }
  assert.equal(row.extra, extra, `${id}#${idx}: extra mismatch`);
  assert.equal(row.remote, remote, `${id}#${idx}: remote mismatch`);
}

function selectWinner(old, rows, onlyLocal) {
  const pool = [{row: old, idx: 0}];
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i];
    if (r.ok !== true) continue;
    if (onlyLocal && r.remote !== false) continue;
    pool.push({row: r, idx: i + 1});
  }
  pool.sort((a, b) => {
    if (Math.abs(a.row.s - b.row.s) > EPS) return b.row.s - a.row.s;
    if (Math.abs(a.row.a - b.row.a) > EPS) return b.row.a - a.row.a;
    const ea = a.row.extra ?? 0;
    const eb = b.row.extra ?? 0;
    if (ea !== eb) return ea - eb;
    return a.idx - b.idx;
  });
  return pool[0].row;
}

function verifyProjectDiff(baseProject, nextProject, changes, id) {
  const expected = structuredClone(baseProject);
  for (const [w, i] of changes) {
    const o = expected.input.fixed[w][i];
    o.width = roundMeters(o.width + DELTA);
  }
  assert.deepEqual(nextProject, expected, `${id}: project diff violates +10cm-only invariant`);
}

function verifyHeader(item, doc822, doc823) {
  assert.equal(doc822.id, item.id, `gf822 id mismatch for ${item.id}`);
  assert.equal(doc823.id, item.id, `gf823 id mismatch for ${item.id}`);
  assert.equal(doc822.key, item.key, `gf822 key mismatch for ${item.id}`);
  assert.equal(doc823.key, item.key, `gf823 key mismatch for ${item.id}`);
  assert(STATUSES.has(doc823.status), `${item.id}: invalid status ${doc823.status}`);
  assert(Array.isArray(doc823.rows), `${item.id}: rows must be array`);
  const blockedCounts = Object.values(doc823.blocked ?? {});
  assert(blockedCounts.every(n => Number.isInteger(n) && n >= 0), `${item.id}: invalid blocked counts`);
  const blockedSum = blockedCounts.reduce((a, b) => a + b, 0);
  assert.equal(doc823.total, blockedSum + doc823.rows.length, `${item.id}: total mismatch`);
  if (doc823.status === 'prior') {
    assert.equal(doc823.total, 0, `${item.id}: prior must have total=0`);
  }
  const expectedOld = {...doc822.rows[doc822.picks.best], extra: 0};
  assert.deepEqual(doc823.old, expectedOld, `${item.id}: old mismatch vs gf822 winner`);
}

export function auditHouse({item, doc822, doc823, prepare, trial}) {
  verifyHeader(item, doc822, doc823);
  const info = livingInfo(doc822.project);
  const fixed = doc822.project.input.fixed;
  for (let i = 0; i < doc823.rows.length; i++) {
    verifyRowMeta(doc823.rows[i], fixed, info, item.id, i);
  }

  const expectedBest = selectWinner(doc823.old, doc823.rows, false);
  const expectedLocal = selectWinner(doc823.old, doc823.rows, true);
  assert.deepEqual(doc823.best, expectedBest, `${item.id}: best ranking mismatch`);
  assert.deepEqual(doc823.local, expectedLocal, `${item.id}: local ranking mismatch`);
  const inPool = target => same(target, doc823.old) || doc823.rows.some(r => same(r, target));
  assert(inPool(doc823.best) && inPool(doc823.local), `${item.id}: pick outside old/rows`);

  if (doc823.status !== 'gain') {
    assert.deepEqual(doc823.best, doc823.old, `${item.id}: non-gain best must equal old`);
    assert.deepEqual(doc823.local, doc823.old, `${item.id}: non-gain local must equal old`);
    assert.deepEqual(doc823.project, doc822.project, `${item.id}: non-gain project mutated`);
    return {id: item.id, ok: true, replayed: 0};
  }

  assert(!same(doc823.best, doc823.old), `${item.id}: gain must improve over old`);
  verifyProjectDiff(doc822.project, doc823.project, doc823.best.changes, item.id);
  const env = prepare(item, doc822);
  const resBest = trial(env, {changes: doc823.best.changes, extra: doc823.best.extra});
  assert.equal(resBest.row.hash, doc823.best.hash, `${item.id}: best replay hash mismatch`);
  assert.deepEqual(resBest.row, doc823.best, `${item.id}: best replay row mismatch`);
  assert.deepEqual(resBest.project, doc823.project, `${item.id}: best replay project mismatch`);

  let replayed = 1;
  if (!same(doc823.local, doc823.old) && !same(doc823.local, doc823.best)) {
    const resLocal = trial(env, {changes: doc823.local.changes, extra: doc823.local.extra});
    assert.equal(resLocal.row.hash, doc823.local.hash, `${item.id}: local replay hash mismatch`);
    assert.deepEqual(resLocal.row, doc823.local, `${item.id}: local replay row mismatch`);
    verifyProjectDiff(doc822.project, resLocal.project, doc823.local.changes, item.id);
    replayed = 2;
  }
  return {id: item.id, ok: true, replayed};
}

async function runCli() {
  const {prepare, trial} = await import('./run.mjs');
  const {panel} = await import('../gf821/run.mjs');
  const part = Number(process.argv[2] ?? 0);
  const total = Number(process.argv[3] ?? 1);
  assert(Number.isInteger(total) && total >= 1, 'Invalid total');
  assert(Number.isInteger(part) && part >= 0 && part < total, 'Invalid part');

  const items = panel();
  assert.equal(items.length, 48, `Expected 48 houses in panel, got ${items.length}`);
  for (let i = 0; i < items.length; i++) {
    if (i % total !== part) continue;
    const item = items[i];
    const doc822 = JSON.parse(readFileSync(`outputs/gf822/rows/${item.id}.json`, 'utf8'));
    const doc823 = JSON.parse(readFileSync(`outputs/gf823/rows/${item.id}.json`, 'utf8'));
    const result = auditHouse({item, doc822, doc823, prepare, trial});
    console.log(JSON.stringify(result));
  }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  runCli().catch(err => {
    process.stderr.write(`${err?.stack ?? err}\n`);
    process.exit(1);
  });
}

import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {findRoom} from '../gf5/geometry.mjs';

const EPS = 1e-6;

function assertFinite(v, msg) {
  assert(typeof v === 'number' && Number.isFinite(v), msg);
}

function verifyRowConstraints(row, base, tag) {
  assert(row && typeof row === 'object' && typeof row.ok === 'boolean', `${tag}: invalid ok`);
  if (!row.ok) {
    assert(typeof row.reason === 'string' && row.reason.trim().length > 0, `${tag}: empty failure reason`);
    return;
  }
  assert.equal(row.reason, '', `${tag}: ok row must have empty reason`);
  assert(row.cm === 10 || row.cm === 5, `${tag}: invalid cm ${row.cm}`);
  assert(Number.isInteger(row.extra) && row.extra >= 0, `${tag}: invalid extra`);
  for (const k of ['a', 'rays', 'loss', 'shadow', 'third']) assertFinite(row[k], `${tag}: non-finite ${k}`);
  assert(typeof row.hash === 'string' && row.hash.length > 0 && row.hash !== base.hash, `${tag}: invalid hash`);
  assert(row.a >= base.a - EPS, `${tag}: quality A regression`);
  assert(row.rays <= base.rays + EPS, `${tag}: privacy regression`);
  assert(row.loss <= EPS && row.shadow <= EPS && row.third <= EPS, `${tag}: light/shadow/third loss > EPS`);
}

function pickBest(candidates, mode) {
  let best = candidates[0];
  for (let k = 1; k < candidates.length; k++) {
    const cur = candidates[k];
    const r = cur.row;
    const b = best.row;
    if (r.cm !== b.cm) {
      if (r.cm > b.cm) best = cur;
      continue;
    }
    if (mode === 'minimal') {
      if (r.extra !== b.extra) {
        if (r.extra < b.extra) best = cur;
      } else if (r.a > b.a + EPS) {
        best = cur;
      }
    } else if (r.a > b.a + EPS || (Math.abs(r.a - b.a) <= EPS && r.extra < b.extra)) {
      best = cur;
    }
  }
  return best.idx;
}

function independentPicks(rows, base, id) {
  const okRows = [];
  for (let i = 0; i < rows.length; i++) {
    verifyRowConstraints(rows[i], base, `${id}#${i}`);
    if (rows[i].ok) okRows.push({idx: i, row: rows[i]});
  }
  if (!okRows.length) return {minimal: -1, quality: -1};
  return {minimal: pickBest(okRows, 'minimal'), quality: pickBest(okRows, 'quality')};
}

function livingWindows(project, findRoomFn) {
  const {rooms, level, fixed} = project.input;
  const set = new Set();
  for (let w = 0; w < fixed.length; w++) {
    for (let i = 0; i < fixed[w].length; i++) {
      const o = fixed[w][i];
      if (o.kind === 'window' && findRoomFn(rooms, level, w, o)?.use === 'living') set.add(`${w}:${i}`);
    }
  }
  assert(set.size > 0, 'Base project has no living windows');
  return set;
}

function verifyProjectVariant(baseProject, row, livingSet, projectForFn, tag) {
  assert(Array.isArray(row.changes) && row.changes.length > 0, `${tag}: missing changes`);
  assert(Array.isArray(row.shifts) && row.shifts.length === row.changes.length, `${tag}: shifts length mismatch`);
  const changeMap = new Map();
  for (let j = 0; j < row.changes.length; j++) {
    const [w, i] = row.changes[j];
    const key = `${w}:${i}`;
    assert(!changeMap.has(key), `${tag}: duplicate change ${key}`);
    const s = row.shifts[j];
    if (row.cm === 10) assert.equal(s, 0, `${tag}: shift must be 0 for +10cm`);
    else assert(s === 1 || s === -1, `${tag}: shift must be +-1 for +5cm`);
    changeMap.set(key, s);
  }
  for (const key of livingSet) assert(changeMap.has(key), `${tag}: missing living window ${key}`);
  assert.equal(row.extra, changeMap.size - livingSet.size, `${tag}: extra count mismatch`);

  const next = projectForFn(baseProject, row);
  for (const k of new Set([...Object.keys(baseProject), ...Object.keys(next)])) {
    if (k !== 'input') assert.deepEqual(next[k], baseProject[k], `${tag}: mutated top-level field ${k}`);
  }
  for (const k of new Set([...Object.keys(baseProject.input), ...Object.keys(next.input)])) {
    if (k !== 'fixed' && k !== 'gf824') assert.deepEqual(next.input[k], baseProject.input[k], `${tag}: mutated input.${k}`);
  }
  const baseFixed = baseProject.input.fixed;
  const nextFixed = next.input.fixed;
  assert.equal(nextFixed.length, baseFixed.length, `${tag}: wall count changed`);
  const dw = row.cm / 100;
  for (let w = 0; w < baseFixed.length; w++) {
    assert.equal(nextFixed[w].length, baseFixed[w].length, `${tag}: opening count changed on wall ${w}`);
    for (let i = 0; i < baseFixed[w].length; i++) {
      const bO = baseFixed[w][i];
      const nO = nextFixed[w][i];
      const key = `${w}:${i}`;
      if (!changeMap.has(key)) {
        assert.deepEqual(nO, bO, `${tag}: untouched opening ${key} changed`);
        continue;
      }
      assert(bO.kind === 'window' && nO.kind === 'window', `${tag}: non-window changed ${key}`);
      const du = row.cm === 5 ? 0.025 * changeMap.get(key) : 0;
      assert(Math.abs(nO.width - bO.width - dw) <= EPS, `${tag}: width delta mismatch on ${key}`);
      assert(Math.abs(nO.u - bO.u - du) <= EPS, `${tag}: u shift mismatch on ${key}`);
      assert.deepEqual({...nO, width: bO.width, u: bO.u}, bO, `${tag}: protected opening fields changed on ${key}`);
    }
  }
}

export function auditHouse({item, doc827, doc828, projectForFn, measureFn, findRoomFn = findRoom}) {
  assert.equal(doc827.id, item.id, `gf827 id mismatch for ${item.id}`);
  assert.equal(doc828.id, item.id, `gf828 id mismatch for ${item.id}`);
  assert.equal(doc827.key, item.key, `gf827 key mismatch for ${item.id}`);
  assert.equal(doc828.key, item.key, `gf828 key mismatch for ${item.id}`);
  assert.deepEqual(doc828.base, doc827.base, `${item.id}: base mismatch vs gf827`);
  assert(Array.isArray(doc827.rows) && Array.isArray(doc828.rows), `${item.id}: rows must be array`);
  assert(doc828.rows.length >= doc827.rows.length, `${item.id}: gf828 rows shorter than gf827`);
  assert.deepEqual(doc828.rows.slice(0, doc827.rows.length), doc827.rows, `${item.id}: gf827 prefix altered`);

  const expectedPicks = independentPicks(doc828.rows, doc828.base, item.id);
  assert.deepEqual(doc828.picks, expectedPicks, `${item.id}: picks mismatch`);

  const selected = [...new Set([expectedPicks.minimal, expectedPicks.quality].filter(i => i >= 0))];
  if (!selected.length) return {id: item.id, ok: true, replayed: 0};

  const livingSet = livingWindows(item.project, findRoomFn);
  for (const idx of selected) {
    verifyProjectVariant(item.project, doc828.rows[idx], livingSet, projectForFn, `${item.id}#${idx}`);
  }
  const pickedRows = selected.map(i => doc828.rows[i]);
  const replayedDoc = measureFn(item, {...doc828, rows: pickedRows});
  assert.deepEqual(replayedDoc.base, doc828.base, `${item.id}: replay base mismatch`);
  assert.equal(replayedDoc.rows.length, selected.length, `${item.id}: replay rows count mismatch`);
  for (let k = 0; k < selected.length; k++) {
    assert.deepEqual(replayedDoc.rows[k], doc828.rows[selected[k]], `${item.id}: replay row mismatch at ${selected[k]}`);
  }
  return {id: item.id, ok: true, replayed: selected.length};
}

async function runCli() {
  const {panel, projectFor, measure} = await import('./run.mjs');
  const part = Number(process.argv[2] ?? 0);
  const total = Number(process.argv[3] ?? 1);
  assert(Number.isInteger(total) && total >= 1 && Number.isInteger(part) && part >= 0 && part < total, 'Invalid part/total');

  const items = panel();
  for (let i = 0; i < items.length; i++) {
    if (i % total !== part) continue;
    const item = items[i];
    const doc827 = JSON.parse(readFileSync(`outputs/gf827/test/${item.id}.json`, 'utf8'));
    const doc828 = JSON.parse(readFileSync(`outputs/gf828/rows/${item.id}.json`, 'utf8'));
    const res = auditHouse({item, doc827, doc828, projectForFn: projectFor, measureFn: measure});
    console.log(JSON.stringify(res));
  }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  runCli().catch(err => {
    process.stderr.write(`${err?.stack ?? err}\n`);
    process.exit(1);
  });
}

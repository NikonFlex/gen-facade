import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {addSitesHalf, pickBest, reserve, runReserve} from '../tools/hybrid/gf830/reserve.mjs';

test('addSitesHalf restores cm=5 and original shifts on expandSites additions', () => {
  const baseRows = [
    {cm: 5, changes: [[0, 0], [0, 1]], shifts: [-1, 1], extra: 0, repair: null, rule: 10},
    {cm: 5, changes: [[1, 0]], shifts: [1], extra: 1, repair: {walls: [1], spacing: true}, rule: 5},
  ];
  const fakeExpandSites = (_h, rows) => {
    const full = rows.map(r => ({...r, cm: 10, shifts: r.changes.map(() => 0)}));
    if (rows[0].changes[0][0] === 0) {
      return full.concat([{...full[0], repair: {walls: [], sites: [[13, 0, null]]}, rule: full[0].rule + 1}]);
    }
    return full;
  };

  const out = addSitesHalf({}, baseRows, fakeExpandSites);
  assert.equal(out.length, 3);
  assert.deepEqual(out[0], baseRows[0]);
  assert.deepEqual(out[1], baseRows[1]);
  assert.equal(out[2].cm, 5);
  assert.deepEqual(out[2].shifts, [-1, 1]);
  assert.deepEqual(out[2].repair, {walls: [], sites: [[13, 0, null]]});
  assert.equal(out[2].rule, 11);
});

test('pickBest chooses ok row by min extra, max a (EPS 1e-6), min index, or -1', () => {
  assert.equal(pickBest([]), -1);
  assert.equal(pickBest([{ok: false, extra: 0, a: 99}]), -1);

  const rows = [
    {ok: true, extra: 1, a: 99},
    {ok: true, extra: 0, a: 80},
    {ok: true, extra: 0, a: 85},
    {ok: true, extra: 0, a: 85 + 1e-7},
  ];
  assert.equal(pickBest(rows), 2);
});

test('reserve returns {id, key, base, blocked, rows, best} and passes cm=5 rows to measure', () => {
  const item = {id: '641-h01', key: 'k1', project: {input: {level: 3}}};
  const halfRows = [
    {cm: 5, changes: [[0, 0]], shifts: [-1], extra: 0, repair: null, rule: 10},
  ];
  let measuredDoc = null;
  const doc = reserve(item, {
    buildFn: () => ({walls: [], decor: {parts: []}}),
    halfMenuFn: () => ({total: 2, blocked: {'зазор': 1}, geometries: 1, rows: halfRows}),
    expandSitesFn: (_h, rows) => {
      const full = rows.map(r => ({...r, cm: 10, shifts: [0]}));
      return full.concat([{...full[0], repair: {walls: [], sites: [[13, 0, null]]}, rule: 11}]);
    },
    measureFn: (_it, d) => {
      measuredDoc = structuredClone(d);
      return {
        ...d,
        base: {a: 80, hash: 'h-base', rays: 4},
        rows: [
          {...d.rows[0], ok: false, reason: 'Лишний декор'},
          {...d.rows[1], ok: true, reason: '', a: 83, hash: 'h-ok', rays: 4, loss: 0, shadow: 0, third: 0},
        ],
      };
    },
  });

  assert.deepEqual(Object.keys(doc).sort(), ['base', 'best', 'blocked', 'id', 'key', 'rows']);
  assert.equal(doc.id, '641-h01');
  assert.equal(doc.key, 'k1');
  assert.deepEqual(doc.blocked, {'зазор': 1});
  assert.equal(doc.rows.length, 2);
  assert.equal(doc.best, 1);
  assert.ok(measuredDoc.rows.every(r => r.cm === 5 && r.shifts[0] === -1));
});

test('runReserve processes only unsolved gf829/test houses and refuses overwrite', () => {
  const dir = mkdtempSync(join(tmpdir(), 'gf830-reserve-'));
  try {
    const testDir = join(dir, 'test');
    const outDir = join(dir, 'reserve');
    writeFileSync(join(dir, '641-h01.json'), JSON.stringify({id: '641-h01', key: 'k1', rows: [{ok: true}]}));
    writeFileSync(join(dir, '641-h02.json'), JSON.stringify({id: '641-h02', key: 'k2', rows: [{ok: false, reason: 'x'}]}));

    const items = [
      {id: '641-h01', key: 'k1', project: {}},
      {id: '641-h02', key: 'k2', project: {}},
    ];
    const seen = [];
    const reserveFn = item => {
      seen.push(item.id);
      return {id: item.id, key: item.key, base: {a: 80, hash: 'hb', rays: 2}, blocked: {}, rows: [], best: -1};
    };

    const written = runReserve({
      items,
      part: 0,
      total: 1,
      testDir: dir,
      outDir,
      reserveFn,
    });
    assert.deepEqual(seen, ['641-h02']);
    assert.equal(written.length, 1);
    const saved = JSON.parse(readFileSync(join(outDir, '641-h02.json'), 'utf8'));
    assert.equal(saved.id, '641-h02');
    assert.equal(saved.best, -1);

    // Refuses overwrite on second run
    assert.throws(() => runReserve({items, part: 0, total: 1, testDir: dir, outDir, reserveFn}));
  } finally {
    rmSync(dir, {recursive: true, force: true});
  }
});

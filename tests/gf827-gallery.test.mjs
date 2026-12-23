import test from 'node:test';
import assert from 'node:assert/strict';
import {
  build,
  galleryCase,
  pickBestRow,
  prepare,
  runStageBudget,
} from '../tools/hybrid/gf827/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

test('pickBestRow and runStageBudget follow cm desc, a desc, extra asc, and staged +10 then +5 budgets', () => {
  const rows = [
    { cm: 10, ok: false, reason: 'applied', extra: 0, a: null, hash: 'h0', repair: null },
    { cm: 10, ok: false, reason: 'свет', extra: 1, a: null, hash: 'h1', repair: null },
    { cm: 5, ok: true, reason: '', extra: 1, a: 86, hash: 'h2', repair: null },
    { cm: 5, ok: true, reason: '', extra: 0, a: 86, hash: 'h3', repair: null },
    { cm: 5, ok: true, reason: '', extra: 2, a: 90, hash: 'h4', repair: { walls: [0], fold: true } },
  ];

  // Best among ok: cm=5, max a=90 (idx 4) beats a=86 (idx 2, 3)
  const best = pickBestRow(rows);
  assert.equal(best.idx, 4);
  assert.equal(best.row.cm, 5);

  // Budget B=1 tries 1st +10 (fail), then 1st +5 (ok, idx 2 -> 5cm)
  const order = [0, 1, 2, 3, 4];
  const b1 = runStageBudget(rows, order, 1);
  assert.equal(b1.cm, 5);
  assert.equal(b1.s, 50);

  // If +10 succeeds on 2nd try, B=1 falls back to +5 while B=2 gets +10
  const rows2 = [
    { cm: 10, ok: false, reason: 'applied', extra: 0, a: null, hash: 'h0', repair: null },
    { cm: 10, ok: true, reason: '', extra: 1, a: 88, hash: 'h1', repair: null },
    { cm: 5, ok: true, reason: '', extra: 0, a: 85, hash: 'h2', repair: null },
  ];
  assert.equal(runStageBudget(rows2, [0, 1, 2], 1).cm, 5);
  assert.equal(runStageBudget(rows2, [0, 1, 2], 2).cm, 10);
});

test('galleryCase and prepare order 631 before 621, pick first partial 631, explain reasons, and build HTML', () => {
  const fakeProjectFor = (proj, row) => ({ ...proj, chosen: row.hash });
  const fakeRender = (_id, _old, next) => [
    { wall: 1, old: PNG_A, best: next.chosen ? PNG_B : PNG_A, changes: next.chosen ? [{living: true}, {living: false}] : [] },
  ];

  const doc621 = {
    id: '621-h01',
    key: '621-h01',
    base: { a: 84 },
    stages: { 10: { total: 1, blocked: {}, geometries: 1 }, 5: { total: 0, blocked: {}, geometries: 0 } },
    rows: [{ cm: 10, ok: true, reason: '', extra: 0, a: 90, hash: 'f1', repair: null }],
  };
  const doc631Partial = {
    id: '631-h01',
    key: '631-h01',
    base: { a: 82 },
    stages: {
      10: { total: 1, blocked: { отбраковка_до_проб: 3 }, geometries: 1 },
      5: { total: 1, blocked: {}, geometries: 1 },
    },
    rows: [
      { cm: 10, ok: false, reason: 'applied', extra: 0, a: null, hash: 'p0', repair: null },
      {
        cm: 5,
        ok: true,
        reason: '',
        extra: 1,
        a: 88,
        hash: 'p1',
        repair: { walls: [], link: { walls: [0], shade: true, pilaster: false, anchors: [[0, 0, 57]] } },
      },
    ],
  };
  const doc631Blocked = {
    id: '631-h02',
    key: '631-h02',
    base: { a: 80 },
    stages: {
      10: { total: 0, blocked: { геометрия: 2 }, geometries: 0 },
      5: { total: 1, blocked: {}, geometries: 1 },
    },
    rows: [{ cm: 5, ok: false, reason: 'свет', extra: 0, a: null, hash: 'b0', repair: null }],
  };

  const c621 = galleryCase(
    { id: '621-h01', project: {} },
    doc621,
    { rule: [0], net: [0] },
    [{ index: 0, reason: '' }],
    fakeRender,
    fakeProjectFor
  );
  const c631P = galleryCase(
    { id: '631-h01', project: {} },
    doc631Partial,
    { rule: [0, 1], net: [0, 1] },
    [
      {
        index: 0,
        reason: 'applied',
        lost: [{ wall: 1, opening: 2, code: 57, label: 'Ламели', count: 1 }],
        added: [{ wall: 2, opening: null, code: 58, label: 'Рольставни', count: 1 }],
      },
      { index: 1, reason: '' },
    ],
    fakeRender,
    fakeProjectFor
  );
  assert.equal(c631P.walls[0].requested, 1);
  assert.equal(c631P.walls[0].related, 1);
  const c631B = galleryCase(
    { id: '631-h02', project: {} },
    doc631Blocked,
    { rule: [0], net: [0] },
    [{ index: 0, reason: 'свет' }],
    fakeRender,
    fakeProjectFor
  );

  // Pass 621 first to verify prepare() puts 631 first
  const prep = prepare({ cases: [c621, c631B, c631P] });
  assert.equal(prep.cases[0].series, '631');
  assert.equal(prep.cases[2].series, '621');
  assert.equal(prep.cases[prep.initial].id, '631-h01'); // first partial 631
  assert.equal(prep.summary['631'].partial, 1);
  assert.equal(prep.summary['631'].blocked, 1);
  assert.equal(prep.summary['621'].full, 1);

  // Real object formatting in lost/added (no [object Object]), real row failures win over screen blocked
  assert.ok(c631P.issues.some((t) => /Ламели.*стена 1/.test(t)), `lost label/wall missing: ${c631P.issues}`);
  assert.ok(c631P.issues.some((t) => /Рольставни.*стена 2/.test(t)), `added label/wall missing: ${c631P.issues}`);
  assert.ok(!c631P.issues.some((t) => /\[object Object\]/.test(t)));
  assert.ok(!c631P.issues.some((t) => /отбраковка_до_проб/.test(t)), 'screen blocked must not appear when stage had rows');
  assert.ok(c631P.issues.some((t) => /Выбранный способ монтажа/.test(t) && /Подгонка ламелей и рольставней/.test(t)));
  assert.ok(!c631P.issues.some((t) => /Помогла подгонка/.test(t)));

  // When stage +10 had 0 rows (doc631Blocked), screen blocked IS shown for +10
  assert.ok(c631B.issues.some((t) => /\+10/.test(t) && /нарушена геометрия/.test(t)));
  assert.ok(c631B.issues.some((t) => /\+5/.test(t) && /снизилась освещённость/.test(t)));

  for (const line of [...c631P.issues, ...c631B.issues]) {
    assert.ok(!line.includes(':') && !line.includes(';'), `colon/semicolon in issue: ${line}`);
  }

  const html = build({ cases: [c621, c631B, c631P] });
  assert.match(html, /GF8\.27/);
  assert.match(html, /631-h01/);
  assert.match(html, /2,5 см/);
  assert.match(html, /односторонн/i);
  assert.match(html, /1 проба на шаг/);
  assert.match(html, /2 пробы на шаг/);
  assert.doesNotMatch(html, /B\s*=\s*1|B\s*=\s*2/);
  assert.match(html, /id="house"/);
  assert.match(html, /id="series"/);
  assert.equal((html.match(/<img alt="">/g) || []).length, 2);
  assert.doesNotMatch(html, /\/\*PAYLOAD\*\//);
});

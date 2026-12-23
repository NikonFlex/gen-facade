import test from 'node:test';
import assert from 'node:assert/strict';
import { build, pickWall, prepare } from '../tools/hybrid/gf831/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

function makeData() {
  return {
    cases: [
      {
        id: '671-h01',
        baseA: 82,
        oldPossible: true,
        possible: true,
        methods: {
          old: { ok: true, a: 88, extra: 0, action: 'Обычный монтаж', changes: [{ wall: 1, opening: 1, living: true, shift: 0, sill: 0 }] },
          rule: { ok: true, a: 88, extra: 0, action: 'Обычный монтаж', changes: [{ wall: 1, opening: 1, living: true, shift: 0, sill: 0 }] },
          net: { ok: true, a: 88, extra: 0, action: 'Обычный монтаж', changes: [{ wall: 1, opening: 1, living: true, shift: 0, sill: 0 }] },
          best: { ok: true, a: 88, extra: 0, action: 'Обычный монтаж', changes: [{ wall: 1, opening: 1, living: true, shift: 0, sill: 0 }] },
        },
        issues: [],
        walls: [{ wall: 1, source: PNG_A, old: PNG_B, rule: PNG_B, net: PNG_B, best: PNG_B }],
      },
      {
        id: '671-h02',
        baseA: 80,
        oldPossible: false,
        possible: true,
        methods: {
          old: { ok: false, a: 80, extra: 0, action: 'Отказ', changes: [] },
          rule: { ok: false, a: 80, extra: 0, action: 'Отказ', changes: [] },
          net: {
            ok: true,
            a: 89,
            extra: 1,
            action: 'Сдвиг центра и подоконник',
            changes: [
              { wall: 1, opening: 1, living: true, shift: 0, sill: 0 },
              { wall: 2, opening: 2, living: true, shift: 5, sill: -10 },
            ],
          },
          best: {
            ok: true,
            a: 89,
            extra: 1,
            action: 'Сдвиг центра и подоконник',
            changes: [
              { wall: 1, opening: 1, living: true, shift: 0, sill: 0 },
              { wall: 2, opening: 2, living: true, shift: 5, sill: -10 },
            ],
          },
        },
        issues: [],
        walls: [
          { wall: 1, source: PNG_A, old: PNG_A, rule: PNG_A, net: PNG_B, best: PNG_B },
          { wall: 2, source: PNG_A, old: PNG_A, rule: PNG_A, net: PNG_B, best: PNG_B },
        ],
      },
      {
        id: '671-h03',
        baseA: 78,
        oldPossible: false,
        possible: false,
        methods: {
          old: { ok: false, a: 78, extra: 0, action: '', changes: [] },
          rule: { ok: false, a: 78, extra: 0, action: '', changes: [] },
          net: { ok: false, a: 78, extra: 0, action: '', changes: [] },
          best: { ok: false, a: 78, extra: 0, action: '', changes: [] },
        },
        issues: ['Потеря света сверх допуска'],
        walls: [{ wall: 1, source: PNG_A, old: PNG_A, rule: PNG_A, net: PNG_A, best: PNG_A }],
      },
    ],
  };
}

test('prepare picks house with new net success, wall with shift/sill change, and computes 75% summary', () => {
  const prep = prepare(makeData());
  assert.equal(prep.initial, 1); // 671-h02: old failed, net succeeded
  assert.equal(prep.initialMethod, 'net');
  assert.equal(pickWall(prep.cases[1], 'net'), 2); // wall 2 has shift=5, sill=-10
  assert.equal(prep.summary.total, 3);
  assert.equal(prep.summary.oldPossible, 1);
  assert.equal(prep.summary.possible, 2);
  assert.equal(prep.summary.methods.net.ok, 2);
  assert.equal(prep.summary.methods.net.gained, 1);
  assert.deepEqual(prep.filters.new_net, [1]);
  assert.deepEqual(prep.filters.refusal, [2]);
});

test('build generates standalone Russian HTML with 2 .pair img, 4 methods, 75% goal, and agreement note', () => {
  const html = build(makeData());
  assert.match(html, /GF8\.31/);
  assert.match(html, /671-h02/);
  assert.match(html, /75%/);
  assert.match(html, /согласования/i);
  assert.match(html, /id="house"/);
  assert.match(html, /id="methods"/);
  assert.equal((html.match(/<img alt="">/g) || []).length, 2);
  assert.doesNotMatch(html, /\/\*PAYLOAD\*\//);
});

test('prepare rejects non-integer shift/sill or 0-based wall/opening', () => {
  const badShift = makeData();
  badShift.cases[1].methods.net.changes[1].shift = 2.5;
  assert.throws(() => prepare(badShift), /shift|цел/i);

  const badWall = makeData();
  badWall.cases[0].walls[0].wall = 0;
  assert.throws(() => prepare(badWall), /стен|wall/i);
});

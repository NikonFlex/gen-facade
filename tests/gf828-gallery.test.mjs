import test from 'node:test';
import assert from 'node:assert/strict';
import { build, pickWall, prepare } from '../tools/hybrid/gf828/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const PNG_C =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';

function makeData() {
  return {
    cases: [
      {
        id: '621-h01',
        oldCm: 5,
        baseA: 80,
        issues: [],
        minimal: { cm: 10, a: 86, extra: 0, repair: 'Обычный монтаж' },
        quality: { cm: 10, a: 86, extra: 0, repair: 'Обычный монтаж' },
        walls: [
          {
            wall: 1,
            old: PNG_A,
            minimal: PNG_B,
            quality: PNG_B,
            changes: {
              minimal: [{ opening: 1, living: true, from: 1.2, to: 1.3, shift: 0 }],
              quality: [{ opening: 1, living: true, from: 1.2, to: 1.3, shift: 0 }],
            },
          },
        ],
      },
      {
        id: '631-h33',
        oldCm: 5,
        baseA: 82,
        issues: [],
        minimal: { cm: 10, a: 85, extra: 0, repair: 'Подгонка ламелей' },
        quality: { cm: 10, a: 94, extra: 2, repair: 'Обычный монтаж' },
        walls: [
          {
            wall: 1,
            old: PNG_A,
            minimal: PNG_B,
            quality: PNG_B,
            changes: {
              minimal: [{ opening: 1, living: true, from: 1.2, to: 1.3, shift: 0 }],
              quality: [{ opening: 1, living: true, from: 1.2, to: 1.3, shift: 0.025 }],
            },
          },
          {
            wall: 2,
            old: PNG_A,
            minimal: PNG_A,
            quality: PNG_C,
            changes: {
              minimal: [],
              quality: [{ opening: 2, living: false, from: 1.0, to: 1.1, shift: -0.025 }],
            },
          },
        ],
      },
      {
        id: '631-h40',
        oldCm: 0,
        baseA: 78,
        issues: ['Потеря света сверх допуска'],
        minimal: { cm: 0, a: 78, extra: 0, repair: '' },
        quality: { cm: 0, a: 78, extra: 0, repair: '' },
        walls: [
          {
            wall: 1,
            old: PNG_A,
            minimal: PNG_A,
            quality: PNG_A,
            changes: { minimal: [], quality: [] },
          },
        ],
      },
    ],
  };
}

test('prepare picks 631 house with different extra, chooses differing wall, and builds filters', () => {
  const prep = prepare(makeData());
  assert.equal(prep.cases[prep.initial].id, '631-h33');
  assert.equal(pickWall(prep.cases[prep.initial]), 2); // wall 2 differs between minimal and quality
  assert.equal(prep.summary.total, 3);
  assert.equal(prep.summary.diffExtra, 1);
  assert.equal(prep.summary.gainCm, 2);
  assert.equal(prep.summary.refusal, 1);
  assert.equal(prep.summary.single, 1);
  assert.deepEqual(prep.filters.diff_extra, [prep.initial]);
});

test('build generates standalone Russian HTML with 3 .pair img, shift support, and no colons in prose', () => {
  const html = build(makeData());
  assert.match(html, /GF8\.28/);
  assert.match(html, /631-h33/);
  assert.match(html, /id="house"/);
  assert.match(html, /id="walls"/);
  assert.match(html, /class="pair"/);
  assert.equal((html.match(/<img alt="">/g) || []).length, 3);
  assert.match(html, /не инженерные/i);
  assert.match(html, /доля выполненных применимых рекомендаций/i);
  assert.doesNotMatch(html, /\/\*PAYLOAD\*\//);
});

test('prepare rejects 0-based wall/opening or out-of-range a', () => {
  const badWall = makeData();
  badWall.cases[0].walls[0].wall = 0;
  assert.throws(() => prepare(badWall), /стен|wall/i);

  const badOpening = makeData();
  badOpening.cases[0].walls[0].changes.minimal[0].opening = 0;
  assert.throws(() => prepare(badOpening), /окн|opening/i);

  const badA = makeData();
  badA.cases[0].quality.a = 105;
  assert.throws(() => prepare(badA), /a|0\.\.100/i);
});

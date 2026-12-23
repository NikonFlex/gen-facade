import test from 'node:test';
import assert from 'node:assert/strict';
import { build, pickWall, prepare } from '../tools/hybrid/gf823/gallery.mjs';

const PNG_1X1 =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';

function makeData() {
  return {
    cases: [
      {
        id: '601-h01',
        status: 'prior',
        old: { s: 100, a: 90 },
        best: { s: 100, a: 90 },
        loss: 0.4,
        extra: 0,
        attempts: 1,
        issues: [],
        walls: [{ wall: 1, old: PNG_1X1, best: PNG_1X1, changes: [] }],
      },
      {
        id: '601-h02',
        status: 'gain',
        old: { s: 75, a: 84 },
        best: { s: 100, a: 88 },
        loss: 1.8,
        extra: 0,
        attempts: 3,
        issues: [],
        walls: [
          {
            wall: 1,
            old: PNG_1X1,
            best: PNG_1X1,
            changes: [{ opening: 1, living: true, from: 1.2, to: 1.3 }],
          },
        ],
      },
      {
        id: '601-h03',
        status: 'gain',
        old: { s: 66.7, a: 82 },
        best: { s: 100, a: 86 },
        loss: 2.5,
        extra: 1,
        attempts: 5,
        issues: [],
        walls: [
          {
            wall: 1,
            old: PNG_1X1,
            best: PNG_1X1,
            changes: [{ opening: 1, living: true, from: 1.2, to: 1.3 }],
          },
          {
            wall: 2,
            old: PNG_1X1,
            best: PNG_1X1,
            changes: [{ opening: 2, living: false, from: 1.0, to: 1.1 }],
          },
        ],
      },
      {
        id: '601-h04',
        status: 'blocked',
        old: { s: 66.7, a: 80 },
        best: { s: 66.7, a: 80 },
        loss: 0.9,
        extra: 0,
        attempts: 6,
        issues: ['Недостаточная ширина простенка на стене 1'],
        walls: [{ wall: 1, old: PNG_1X1, best: PNG_1X1, changes: [] }],
      },
    ],
  };
}

test('prepare computes summary, filters, and picks gain with extra edit on another wall by default', () => {
  const prep = prepare(makeData());
  assert.equal(prep.initial, 2); // 601-h03 (gain + extra on wall 2)
  assert.equal(prep.summary.total, 4);
  assert.equal(prep.summary.prior, 1);
  assert.equal(prep.summary.gain, 2);
  assert.equal(prep.summary.blocked, 1);
  assert.equal(prep.summary.oldFull, 1);
  assert.equal(prep.summary.bestFull, 3);
  assert.deepEqual(prep.filters.gain, [1, 2]);
  assert.deepEqual(prep.filters.extra, [2]);
  assert.deepEqual(prep.filters.blocked, [3]);
});

test('pickWall prefers wall with both living and extra changes, then living changes', () => {
  const mixed = {
    walls: [
      { wall: 1, changes: [{ opening: 1, living: false, from: 1.0, to: 1.1 }] },
      {
        wall: 2,
        changes: [
          { opening: 1, living: true, from: 1.2, to: 1.3 },
          { opening: 2, living: false, from: 1.0, to: 1.1 },
        ],
      },
      { wall: 3, changes: [{ opening: 1, living: true, from: 1.2, to: 1.3 }] },
    ],
  };
  assert.equal(pickWall(mixed), 2);

  const livingOnly = {
    walls: [
      { wall: 1, changes: [{ opening: 1, living: false, from: 1.0, to: 1.1 }] },
      { wall: 2, changes: [{ opening: 1, living: true, from: 1.2, to: 1.3 }] },
    ],
  };
  assert.equal(pickWall(livingOnly), 2);
});

test('build embeds JSON payload into autonomous Russian HTML page', () => {
  const html = build(makeData());
  assert.match(html, /Окна одного дома/);
  assert.match(html, /601-h03/);
  assert.match(html, /Синтетические дома\. Исследовательские варианты/);
  assert.match(html, /лимит трёх размеров/i);
  assert.match(html, /проверок движком/i);
  assert.match(html, /ставни/i);
  assert.doesNotMatch(html, /\/\*PAYLOAD\*\//);
});

test('prepare rejects invalid status, 0-based wall/opening, duplicate ids, or out-of-range metrics', () => {
  const badStatus = makeData();
  badStatus.cases[0].status = 'unknown';
  assert.throws(() => prepare(badStatus), /статус|status/i);

  const zeroWall = makeData();
  zeroWall.cases[0].walls[0].wall = 0;
  assert.throws(() => prepare(zeroWall), /стен|wall/i);

  const zeroOpening = makeData();
  zeroOpening.cases[1].walls[0].changes[0].opening = 0;
  assert.throws(() => prepare(zeroOpening), /окн|проём|opening/i);

  const badScore = makeData();
  badScore.cases[0].best.s = 120;
  assert.throws(() => prepare(badScore), /оценк|0\.\.100|s/i);
});

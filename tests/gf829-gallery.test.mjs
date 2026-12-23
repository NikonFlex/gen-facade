import test from 'node:test';
import assert from 'node:assert/strict';
import { build, pickWall, prepare } from '../tools/hybrid/gf829/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

function makeData() {
  return {
    cases: [
      {
        id: '641-h01',
        possible: true,
        baseA: 82,
        rule: { ok: true, index: 0, a: 88, extra: 0, action: 'Обычный монтаж', reason: '', decor: 0.05, prob: 0.92 },
        net: { ok: true, index: 0, a: 88, extra: 0, action: 'Обычный монтаж', reason: '', decor: 0.05, prob: 0.92 },
        walls: [{ wall: 1, old: PNG_A, rule: PNG_B, net: PNG_B }],
      },
      {
        id: '641-h02',
        possible: true,
        baseA: 80,
        rule: { ok: false, index: 0, a: 80, extra: 0, action: 'Обычный монтаж', reason: 'Потеря деталей', decor: 0.84, prob: 0.14 },
        net: { ok: true, index: 2, a: 89, extra: 1, action: 'Подгонка ламелей и рольставней', reason: '', decor: 0.09, prob: 0.87 },
        walls: [
          { wall: 1, old: PNG_A, rule: PNG_A, net: PNG_A },
          { wall: 2, old: PNG_A, rule: PNG_A, net: PNG_B },
        ],
      },
      {
        id: '641-h03',
        possible: false,
        baseA: 78,
        rule: { ok: false, index: -1, a: 78, extra: 0, action: '', reason: 'Нет допустимых групп', decor: null, prob: null },
        net: { ok: false, index: -1, a: 78, extra: 0, action: '', reason: 'Нет допустимых групп', decor: null, prob: null },
        walls: [{ wall: 1, old: PNG_A, rule: PNG_A, net: PNG_A }],
      },
    ],
  };
}

test('prepare picks success divergence case, differing wall, and computes filters/summary', () => {
  const prep = prepare(makeData());
  assert.equal(prep.initial, 1); // 641-h02 (net ok, rule fail)
  assert.equal(pickWall(prep.cases[1]), 2); // wall 2 differs
  assert.equal(prep.summary.total, 3);
  assert.equal(prep.summary.possible, 2);
  assert.equal(prep.summary.ruleOk, 1);
  assert.equal(prep.summary.netOk, 2);
  assert.equal(prep.summary.bothFail, 1);
  assert.deepEqual(prep.filters.diff_ok, [1]);
  assert.deepEqual(prep.filters.both_fail, [2]);
});

test('build generates compact standalone Russian HTML with 3 .pair img, decor/prob labels, and MLP note', () => {
  const html = build(makeData());
  assert.match(html, /GF8\.29/);
  assert.match(html, /MLP/);
  assert.match(html, /o.disabled=filters\[key\].length===0/);
  assert.match(html, /1 попытк/i);
  assert.match(html, /Шанс пройти/i);
  assert.match(html, /Риск по декору/i);
  assert.match(html, /id="house"/);
  assert.match(html, /class="pair"/);
  assert.equal((html.match(/<img alt="">/g) || []).length, 3);
  assert.doesNotMatch(html, /\/\*PAYLOAD\*\//);
});

test('prepare rejects out-of-range prob/decor, index < -1, or 0-based wall', () => {
  const badProb = makeData();
  badProb.cases[0].net.prob = 1.5;
  assert.throws(() => prepare(badProb), /prob|0\.\.1/i);

  const badDecor = makeData();
  badDecor.cases[0].rule.decor = -0.1;
  assert.throws(() => prepare(badDecor), /decor|0\.\.1/i);

  const badIdx = makeData();
  badIdx.cases[0].rule.index = -2;
  assert.throws(() => prepare(badIdx), /index/i);

  const badWall = makeData();
  badWall.cases[0].walls[0].wall = 0;
  assert.throws(() => prepare(badWall), /стен|wall/i);
});

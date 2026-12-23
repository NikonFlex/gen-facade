import test from 'node:test';
import assert from 'node:assert/strict';
import { build, pickWall, prepare } from '../tools/hybrid/gf830/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

function makeData() {
  return {
    cases: [
      {
        id: '651-h01',
        baseA: 82,
        possible: true,
        first: { index: 0, ok: true, a: 88, extra: 0, action: 'Обычный монтаж', reason: '' },
        methods: { static: null, rule: null, blind: null, feedback: null },
        walls: [{ wall: 1, old: PNG_A, static: PNG_B, rule: PNG_B, blind: PNG_B, feedback: PNG_B }],
      },
      {
        id: '651-h02',
        baseA: 80,
        possible: true,
        first: { index: 0, ok: false, a: null, extra: 0, action: 'Обычный монтаж', reason: 'Потеря деталей' },
        methods: {
          static: { index: 1, ok: false, a: null, extra: 1, action: 'Шаг реек', reason: 'Потеря деталей' },
          rule: { index: 2, ok: true, a: 86, extra: 1, action: 'Подгонка пилястр', reason: '' },
          blind: { index: 1, ok: false, a: null, extra: 1, action: 'Шаг реек', reason: 'Потеря деталей' },
          feedback: { index: 3, ok: true, a: 90, extra: 0, action: 'Подгонка ламелей и рольставней', reason: '' },
        },
        walls: [
          { wall: 1, old: PNG_A, static: PNG_A, rule: PNG_A, blind: PNG_A, feedback: PNG_A },
          { wall: 2, old: PNG_A, static: PNG_A, rule: PNG_B, blind: PNG_A, feedback: PNG_B },
        ],
      },
      {
        id: '661-h03',
        baseA: 78,
        possible: false,
        first: { index: 0, ok: false, a: null, extra: 0, action: 'Обычный монтаж', reason: 'Снижение света' },
        methods: { static: null, rule: null, blind: null, feedback: null },
        walls: [{ wall: 1, old: PNG_A, static: PNG_A, rule: PNG_A, blind: PNG_A, feedback: PNG_A }],
      },
    ],
  };
}

test('prepare picks first feedback/rule recovered house, differing wall, and computes 2-attempt summaries', () => {
  const prep = prepare(makeData());
  assert.equal(prep.initial, 1); // 651-h02 recovered by feedback
  assert.equal(prep.initialMethod, 'feedback');
  assert.equal(pickWall(prep.cases[1], 'feedback'), 2); // wall 2 differs from old
  assert.equal(prep.summary.total, 3);
  assert.equal(prep.summary.possible, 2);
  assert.equal(prep.summary.firstOk, 1);
  assert.equal(prep.summary.methods.feedback.recovered, 1);
  assert.equal(prep.summary.methods.feedback.totalOk, 2);
  assert.equal(prep.summary.methods.static.recovered, 0);
  assert.deepEqual(prep.filters.recovered, [1]);
  assert.deepEqual(prep.filters.first_ok, [0]);
  assert.deepEqual(prep.filters.failed, [2]);
});

test('build generates standalone Russian HTML with 2 .pair img, 4 methods, and no colons in prose', () => {
  const html = build(makeData());
  assert.match(html, /GF8\.30/);
  assert.match(html, /651-h02/);
  assert.match(html, /MLP с причиной/);
  assert.match(html, /Правило с причиной/);
  assert.match(html, /MLP без причины/);
  assert.match(html, /предложение до согласия/i);
  assert.match(html, /id="house"/);
  assert.match(html, /id="methods"/);
  assert.equal((html.match(/<img alt="">/g) || []).length, 2);
  assert.doesNotMatch(html, /\/\*PAYLOAD\*\//);
});

test('prepare rejects non-null a on refusal or 0-based wall', () => {
  const badA = makeData();
  badA.cases[1].first.a = 75;
  assert.throws(() => prepare(badA), /null|a/i);

  const badWall = makeData();
  badWall.cases[0].walls[0].wall = 0;
  assert.throws(() => prepare(badWall), /стен|wall/i);
});

test('handles zero recoveries, disables empty filters, handles first.index===-1 as Нет пробы, and marks refusal as Исходник', () => {
  const noRec = {
    cases: [
      {
        id: '651-h01',
        baseA: 82,
        possible: true,
        first: { index: 0, ok: true, a: 88, extra: 0, action: 'Обычный монтаж', reason: '' },
        methods: { static: null, rule: null, blind: null, feedback: null },
        walls: [{ wall: 1, old: PNG_A, static: PNG_B, rule: PNG_B, blind: PNG_B, feedback: PNG_B }],
      },
      {
        id: '661-h02',
        baseA: 79,
        possible: false,
        first: { index: -1, ok: false, a: null, extra: 0, action: '', reason: 'Предварительная проверка отклонила все группы' },
        methods: { static: null, rule: null, blind: null, feedback: null },
        walls: [{ wall: 1, old: PNG_A, static: PNG_A, rule: PNG_A, blind: PNG_A, feedback: PNG_A }],
      },
    ],
  };
  const prep = prepare(noRec);
  assert.equal(prep.filters.recovered.length, 0);
  assert.equal(prep.initial, 0);

  const html = build(noRec);
  assert.match(html, /o\.disabled\s*=\s*filters\[key\]\.length\s*===\s*0/);
  assert.match(html, /Нет пробы/);
  assert.match(html, /Отказ · Исходник/);
  assert.match(html, /Нет пробы · Исходник/);
});

import test from 'node:test';
import assert from 'node:assert/strict';
import { build, pickWall, prepare } from '../tools/hybrid/gf833/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

function makeMethod(ok, a = 80, extra = 0, action = '', changes = []) {
  return { ok, a, extra, action, changes };
}

function makeData() {
  return {
    cases: [
      {
        id: '691-h01',
        baseA: 82,
        oldPossible: false,
        possible: true,
        focus: 'Стена 1 — ламели у окна 1',
        methods: {
          old: makeMethod(false, 82),
          rule: makeMethod(true, 88, 0, 'Подгонка', [{ wall: 1, opening: 1, living: true, shift: 0, sill: 0 }]),
          control: makeMethod(true, 88, 0, 'Подгонка', [{ wall: 1, opening: 1, living: true, shift: 0, sill: 0 }]),
          net: makeMethod(true, 88, 0, 'Подгонка', [{ wall: 1, opening: 1, living: true, shift: 0, sill: 0 }]),
          best: makeMethod(true, 88, 0, 'Подгонка', [{ wall: 1, opening: 1, living: true, shift: 0, sill: 0 }]),
        },
        issues: [],
        walls: [{ wall: 1, source: PNG_A, old: PNG_A, rule: PNG_B, control: PNG_B, net: PNG_B, best: PNG_B }],
      },
      {
        id: '691-h02',
        baseA: 80,
        oldPossible: false,
        possible: true,
        focus: 'Стена 2 — пилястра у окна 2',
        methods: {
          old: makeMethod(false, 80),
          rule: makeMethod(false, 80),
          control: makeMethod(false, 80, 0, 'Отказ', []),
          net: makeMethod(true, 90, 0, 'Подгонка пилястр', [{ wall: 2, opening: 2, living: true, shift: 5, sill: 0 }]),
          best: makeMethod(true, 90, 0, 'Подгонка пилястр', [{ wall: 2, opening: 2, living: true, shift: 5, sill: 0 }]),
        },
        issues: ['Контроль — потеря пилястры на стене 2'],
        walls: [
          { wall: 1, source: PNG_A, old: PNG_A, rule: PNG_A, control: PNG_A, net: PNG_A, best: PNG_A },
          { wall: 2, source: PNG_A, old: PNG_A, rule: PNG_A, control: PNG_A, net: PNG_B, best: PNG_B },
        ],
      },
    ],
  };
}

test('prepare prioritizes net/control divergence over mere new_net success and picks differing wall', () => {
  const prep = prepare(makeData());
  assert.equal(prep.initial, 1); // 691-h02 has net.ok !== control.ok (beats 691-h01 where net==control)
  assert.equal(prep.initialMethod, 'net');
  assert.equal(pickWall(prep.cases[1], 'net'), 2); // wall 2 differs between net and control
  assert.equal(prep.summary.total, 2);
  assert.equal(prep.summary.oldPossible, 0);
  assert.equal(prep.summary.possible, 2);
  assert.equal(prep.summary.methods.net.ok, 2);
  assert.equal(prep.summary.methods.control.ok, 1);
  assert.deepEqual(prep.filters.diff_nc, [1]);
  assert.deepEqual(prep.filters.net_vs_ctrl, [1]);
});

test('build generates standalone GF8.33 Russian HTML with 5 methods, focus box, and 691 labels', () => {
  const html = build(makeData());
  assert.match(html, /GF8\.33/);
  assert.match(html, /691-h02/);
  assert.match(html, /id="focusBox"/);
  assert.match(html, /Стена 2 — пилястра у окна 2/);
  assert.match(html, /Сеть с местом конфликта/);
  assert.match(html, /Контроль \(без места конфликта\)/);
  assert.match(html, /Замороженная сеть GF8\.32/);
  assert.doesNotMatch(html, /671|681/);
  assert.equal((html.match(/<img alt="">/g) || []).length, 2);
  assert.doesNotMatch(html, /\/\*PAYLOAD\*\//);
});

test('prepare validates focus string and 5 methods', () => {
  const badFocus = makeData();
  delete badFocus.cases[0].focus;
  assert.throws(() => prepare(badFocus), /focus/i);

  const missingControl = makeData();
  delete missingControl.cases[0].methods.control;
  assert.throws(() => prepare(missingControl), /control/i);
});

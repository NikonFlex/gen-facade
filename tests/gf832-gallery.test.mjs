import test from 'node:test';
import assert from 'node:assert/strict';
import { build, pickInitial } from '../tools/hybrid/gf832/gallery.mjs';

const PNG_A =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';
const PNG_B =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

function makeData() {
  return {
    cases: [
      {
        id: '681-h01',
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
        id: '681-h02',
        baseA: 80,
        oldPossible: false,
        possible: true,
        methods: {
          old: { ok: false, a: 80, extra: 0, action: 'Отказ', changes: [] },
          rule: {
            ok: true,
            a: 89,
            extra: 0,
            action: 'Адаптация декора',
            changes: [{ wall: 1, opening: 2, living: true, shift: 5, sill: 0 }],
          },
          net: { ok: false, a: 80, extra: 0, action: 'Отказ', changes: [] },
          best: {
            ok: true,
            a: 89,
            extra: 0,
            action: 'Адаптация декора',
            changes: [{ wall: 1, opening: 2, living: true, shift: 5, sill: 0 }],
          },
        },
        issues: ['Прежний набор — потеря деталей', 'MLP — превышена цена правок'],
        walls: [{ wall: 1, source: PNG_A, old: PNG_A, rule: PNG_B, net: PNG_A, best: PNG_B }],
      },
    ],
  };
}

test('pickInitial prefers house with new rule success, otherwise rule/net divergence', () => {
  const data = makeData();
  assert.equal(pickInitial(data.cases), 1); // 681-h02 has new rule success

  const diffOnly = makeData();
  diffOnly.cases[1].methods.old.ok = true; // no longer new rule success, but rule.ok !== net.ok
  assert.equal(pickInitial(diffOnly.cases), 1);
});

test('GF8.32 build adapts GF8.31 cleanly with rule default, 681 labels, zero 671 mentions, and issues header', () => {
  const html = build(makeData());
  assert.match(html, /GF8\.32/);
  assert.match(html, /681/);
  assert.doesNotMatch(html, /671/);
  assert.match(html, /let curIdx=1;/);
  assert.match(html, /let curMethod='rule';/);
  assert.match(html, /Причины проб разных методов/);
  assert.match(html, /объединени[ея] трёх меню/i);
  assert.match(html, /id="house"/);
  assert.match(html, /id="methods"/);
  assert.match(html, /до четырёх попыток/);
});

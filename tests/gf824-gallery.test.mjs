import test from 'node:test';
import assert from 'node:assert/strict';
import { build } from '../tools/hybrid/gf824/gallery.mjs';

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
        repair: '',
        issues: [],
        walls: [{ wall: 1, old: PNG_1X1, best: PNG_1X1, changes: [] }],
      },
      {
        id: '601-h05',
        status: 'gain',
        old: { s: 75, a: 84 },
        best: { s: 100, a: 88 },
        loss: 1.6,
        extra: 1,
        attempts: 4,
        repair: 'Согласован шаг реек и торцов балок над расширенным окном',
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
    ],
  };
}

test('GF8.24 build adapts GF8.23 page for GF8.23 -> GF8.24, shows repair via textContent, keeps browser selectors', () => {
  const html = build(makeData());
  assert.match(html, /GF8\.24/);
  assert.match(html, /Прежний вариант \(GF8\.23\)/);
  assert.match(html, /Новый вариант \(GF8\.24\)/);
  assert.match(html, /шаг реек и торцов балок/i);
  assert.match(html, /адаптация ставней/i);
  assert.match(html, /эксперимент/i);
  assert.match(html, /инженерн/i);
  assert.match(html, /id="repairNote"/);
  assert.match(html, /repairNote.*textContent/s);
  assert.match(html, /Согласован шаг реек и торцов балок над расширенным окном/);

  // Keep GF8.23 browser test selectors intact
  assert.match(html, /id="house"/);
  assert.match(html, /id="walls"/);
  assert.match(html, /id="summary"/);
  assert.match(html, /id="link"/);
  assert.match(html, /class="pair"/);
});

test('GF8.24 build validates c.repair is a string', () => {
  const bad = makeData();
  delete bad.cases[1].repair;
  assert.throws(() => build(bad), /repair/i);
});

test('show the repaired wall when the user has not selected a wall',()=>{
 const html=build(makeData());
 assert.match(html,/if\(c.repairWall\)return c.repairWall/);
});

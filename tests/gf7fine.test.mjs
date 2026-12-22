import assert from 'node:assert/strict';
import test from 'node:test';
import {ACTIONS} from '../tools/hybrid/gf7/engine.mjs';
import {FINE_SHIFTS, measureHouseGf7Fine} from '../tools/hybrid/gf7/fine.mjs';

test('fine.mjs exposes +5 / -5 / +10 cm overrides and keeps ACTIONS intact', () => {
 assert.deepEqual(
  FINE_SHIFTS.map(x => [x.id, x.dShift, x.label]),
  [
   [3, 5, 'Спальня (лучи): сдвиг +5 см'],
   [4, -5, 'Спальня (лучи): сдвиг −5 см'],
   [5, 10, 'Спальня (лучи): сдвиг +10 см'],
  ],
 );
 const before = ACTIONS.map(a => ({...a}));
 // Passing an invalid house triggers an exception, proving try/finally restores ACTIONS.
 assert.throws(() => measureHouseGf7Fine(null, null));
 assert.deepEqual(ACTIONS, before);
});

import assert from 'node:assert/strict';
import test from 'node:test';
import {choose} from '../tools/hybrid/gf828/choice.mjs';

function okRow(overrides = {}) {
 return {
  ok: true,
  reason: '',
  cm: 10,
  extra: 1,
  a: 85,
  rays: 6,
  loss: 0,
  shadow: 0,
  third: 0,
  hash: 'h1',
  changes: [[0, 0]],
  ...overrides,
 };
}

function makeDoc(rows, base = {a: 80, rays: 6, hash: 'base'}) {
 return {base, rows};
}

test('choose returns {-1, -1} when no row is ok', () => {
 const doc = makeDoc([{ok: false, reason: 'отказ'}]);
 assert.deepEqual(choose(doc), {minimal: -1, quality: -1});
});

test('choose maximizes cm first, then differentiates minimal vs quality with EPS=1e-6 and stable index', () => {
 const doc = makeDoc([
  okRow({cm: 5, extra: 0, a: 100, hash: 'h0'}),
  okRow({cm: 10, extra: 2, a: 95, hash: 'h1'}), // quality winner
  okRow({cm: 10, extra: 0, a: 85, hash: 'h2'}), // minimal winner
  okRow({cm: 10, extra: 0, a: 85 + 5e-7, hash: 'h3'}), // tie with idx 2 -> idx 2 wins stably
  okRow({cm: 10, extra: 2, a: 95 + 5e-7, hash: 'h4'}), // tie with idx 1 -> idx 1 wins stably
 ]);
 assert.deepEqual(choose(doc), {minimal: 2, quality: 1});
});

test('choose strictly rejects malformed ok rows and missing refusal reasons', () => {
 // Missing refusal reason
 assert.throws(() => choose(makeDoc([{ok: false, reason: ''}])), /причин/i);
 // Non-empty reason on ok=true
 assert.throws(() => choose(makeDoc([okRow({reason: 'oops'})])), /причин/i);
 // Invalid cm
 assert.throws(() => choose(makeDoc([okRow({cm: 7})])), /cm/i);
 // Negative extra
 assert.throws(() => choose(makeDoc([okRow({extra: -1})])), /extra/i);
 // A < base.a
 assert.throws(() => choose(makeDoc([okRow({a: 79})])), /a/i);
 // rays > base.rays
 assert.throws(() => choose(makeDoc([okRow({rays: 7})])), /rays/i);
 // loss > 1e-6
 assert.throws(() => choose(makeDoc([okRow({loss: 1e-4})])), /loss/i);
 // shadow > 1e-6
 assert.throws(() => choose(makeDoc([okRow({shadow: 1e-4})])), /shadow/i);
 // third > 1e-6
 assert.throws(() => choose(makeDoc([okRow({third: 1e-4})])), /third/i);
 // Missing hash
 assert.throws(() => choose(makeDoc([okRow({hash: ''})])), /hash/i);
 // Empty changes
 assert.throws(() => choose(makeDoc([okRow({changes: []})])), /changes/i);
 // Non-finite number
 assert.throws(() => choose(makeDoc([okRow({a: Number.NaN})])), /a/i);
});

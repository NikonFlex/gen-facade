import test from 'node:test';
import assert from 'node:assert/strict';
import {existsSync, readFileSync} from 'node:fs';
import {join} from 'node:path';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {apply} from '../tools/hybrid/gf5/edit.mjs';
import {
 assertFiniteNumbers,
 findRoom,
 isExpectedError,
 livingMinLux,
 roundMeters,
 streetWalls,
 windowRole,
} from '../tools/hybrid/gf5/geometry.mjs';
import {evaluateBase, evaluateTrial, guardCandidate} from '../tools/hybrid/gf5/inspect.mjs';
import {DEFAULT_SITE, loadHouse, parseShard} from '../tools/hybrid/gf5/measure.mjs';

const actions = JSON.parse(readFileSync('tools/hybrid/gf5/actions.json', 'utf8'));
const h03Dir = '/root/dev/gen-facade-30/tmp/gf37/ready/source/houses/h03';

test('actions.json соответствует контракту: 19 действий без исходника', () => {
 assert.equal(actions.length, 19);
 assert.deepEqual(
  actions.map(a => a.id),
  Array.from({length: 19}, (_, i) => i + 1),
 );
 const keys = new Set();
 for (const a of actions) {
  assert.ok([0, 10, 20, 30].includes(a.living));
  assert.ok([0, -10, -20].includes(a.standard));
  assert.ok([0, -20, 20].includes(a.shift));
  assert.ok(!(a.living === 0 && a.standard === 0 && a.shift === 0));
  if (a.shift !== 0) {
   assert.ok([0, 20].includes(a.living));
   assert.ok([0, -10].includes(a.standard));
  }
  const key = `${a.living}/${a.standard}/${a.shift}`;
  assert.ok(!keys.has(key), `Дубль действия ${key}`);
  keys.add(key);
 }
});

test('geometry: классификация ошибок, роли, округление и уличные стены', () => {
 assert.equal(roundMeters(2.6 + 0.3), 2.9);
 assert.equal(windowRole('living'), 'living');
 assert.equal(windowRole('bath'), 'bath');
 assert.equal(windowRole('bedroom'), 'standard');
 assert.equal(windowRole('kitchen'), 'standard');

 assert.equal(isExpectedError(new Error('Ожидаемый отказ')), true);
 class Constraint extends Error {}
 assert.equal(isExpectedError(new Constraint('Ограничение')), true);
 assert.equal(isExpectedError(new TypeError('Баг')), false);
 assert.equal(isExpectedError(new RangeError('Баг')), false);
 assert.equal(isExpectedError(new ReferenceError('Баг')), false);
 assert.equal(isExpectedError(new assert.AssertionError({message: 'Баг'})), false);

 assert.deepEqual([...streetWalls({plot: {streets: {front: [0], side: [2]}}})], [0, 2]);
 assert.deepEqual([...streetWalls({roles: ['street', 'side', 'street']})], [0, 2]);
 assert.throws(() => streetWalls({}), TypeError);

 assert.throws(() => assertFiniteNumbers({a: NaN}), TypeError);
 assert.throws(() => assertFiniteNumbers({a: [1, Infinity]}), TypeError);
 assert.doesNotThrow(() => assertFiniteNumbers({a: 1, b: null, c: [0, 2.5]}));

 const plan = {floors: [{rooms: [{id: '1-1', use: 'living'}, {id: '2-1', use: 'living'}]}]};
 assert.equal(livingMinLux({'1-1': 300, '2-1': 250}, plan), 250);
 assert.throws(() => livingMinLux({'1-1': 300}, plan), TypeError);
 assert.throws(() => livingMinLux({'1-1': 300, '2-1': NaN}, plan), TypeError);
 assert.throws(() => livingMinLux({}, {floors: [{rooms: [{id: '1-1', use: 'bedroom'}]}]}), TypeError);
});

test('edit.apply: меняет группы правильно, не мутирует вход, фиксирует двери и санузел', () => {
 const project = {
  input: {
   level: 3.0,
   plot: {streets: {front: [0]}},
   rooms: [
    {id: '1-1', use: 'living', wall: 0, floor: 1, from: 0, to: 4},
    {id: '1-2', use: 'bedroom', wall: 0, floor: 1, from: 4, to: 8},
    {id: '1-3', use: 'bath', wall: 0, floor: 1, from: 8, to: 10},
    {id: '1-4', use: 'bedroom', wall: 1, floor: 1, from: 0, to: 6},
   ],
   fixed: [
    [
     {kind: 'window', u: 2.0, width: 1.6, b: 0.3, t: 2.3},
     {kind: 'entry', u: 3.5, width: 0.9, b: 0, t: 2.4},
     {kind: 'window', u: 6.0, width: 1.4, b: 0.95, t: 2.3},
     {kind: 'window', u: 9.0, width: 0.8, b: 1.5, t: 2.4},
    ],
    [{kind: 'window', u: 3.0, width: 1.4, b: 0.95, t: 2.3}],
   ],
  },
 };
 const snapshot = JSON.stringify(project);
 const next = apply(project, {id: 19, living: 20, standard: -10, shift: 20});
 assert.equal(JSON.stringify(project), snapshot);

 // living on street wall: width +0.20, center unchanged
 assert.equal(next.input.fixed[0][0].width, 1.8);
 assert.equal(next.input.fixed[0][0].u, 2.0);
 // entry door: unchanged
 assert.deepEqual(next.input.fixed[0][1], project.input.fixed[0][1]);
 // standard on street wall: width -0.10, center +0.20
 assert.equal(next.input.fixed[0][2].width, 1.3);
 assert.equal(next.input.fixed[0][2].u, 6.2);
 // bath on street wall: unchanged
 assert.deepEqual(next.input.fixed[0][3], project.input.fixed[0][3]);
 // standard on non-street wall: width -0.10, center unchanged
 assert.equal(next.input.fixed[1][0].width, 1.3);
 assert.equal(next.input.fixed[1][0].u, 3.0);
});

test('edit.apply: негативные случаи — вход только fixed, плохие действия, нулевая ширина, вне комнаты', () => {
 const base = {
  input: {
   level: 3.0,
   plot: {streets: {front: [0]}},
   rooms: [{id: '1-1', use: 'bedroom', wall: 0, floor: 1, from: 0, to: 5}],
   fixed: [[{kind: 'window', u: 2.5, width: 0.2, b: 0.95, t: 2.3}]],
  },
 };
 assert.throws(() => apply({input: {level: 3, rooms: []}}, actions[0]), TypeError);
 assert.throws(() => apply({input: {level: 3, rooms: [], fixed: []}}, actions[0]), TypeError);
 assert.throws(() => apply(base, {living: NaN, standard: 0, shift: 0}), TypeError);
 assert.throws(() => apply(base, null), TypeError);
 // non-positive width -> expected Error (not TypeError)
 assert.throws(
  () => apply(base, {living: 0, standard: -20, shift: 0}),
  err => err.constructor === Error,
 );
 // opening outside room -> expected Error
 assert.throws(
  () => findRoom(base.input.rooms, 3.0, 0, {u: 8.0, width: 1.0, b: 0.95}),
  err => err.constructor === Error,
 );
});

test('guardCandidate: архивный guard + потеря applied и снижение outlets', () => {
 const base = {
  light: 200,
  privateRays: 2,
  axes: 1,
  counts: [10, 6, 10],
  checks: [0, 0, 0],
  codes: [10],
  applied: [10, 20, 30],
  outlets: 2,
 };
 assert.deepEqual(guardCandidate(base, {...base}), []);
 assert.ok(guardCandidate(base, {...base, applied: [10, 30]}).includes('applied'));
 assert.ok(guardCandidate(base, {...base, outlets: 1}).includes('outlets'));
 assert.ok(guardCandidate(base, {...base, outlets: NaN}).includes('outlets'));
 assert.ok(guardCandidate(base, {...base, light: 199}).includes('свет'));
 assert.ok(guardCandidate(base, {...base, privateRays: 3}).includes('обзор'));
});

test('measure.parseShard: валидные и невалидные шарды', () => {
 assert.deepEqual(parseShard('0/3'), {index: 0, total: 3});
 assert.deepEqual(parseShard('2/3'), {index: 2, total: 3});
 for (const bad of ['3/3', '-1/3', '0/0', '1', 'a/b', '0/1/2']) {
  assert.throws(() => parseShard(bad), TypeError);
 }
});

test('inspect: реальный дом train ready-h03 — база, успех, отказ, несовпадение audit и проброс инструментальных ошибок', {
 skip: existsSync(h03Dir) && existsSync(DEFAULT_SITE) ? false : 'Нужны локальные данные ready и Studio',
}, () => {
 const {lib} = load(DEFAULT_SITE);
 const house = loadHouse({id: 'ready-h03', dir: h03Dir, split: 'train'});
 const cache = new Map();
 const baseCtx = evaluateBase(lib, house, cache);

 for (const key of ['lux', 'rays', 'light', 'privateRays', 'observers', 'axes', 'living', 'outlets', 'checks', 'applied']) {
  assert.ok(Object.hasOwn(baseCtx.result, key), `Нет ключа ${key}`);
 }
 assert.ok(Number.isFinite(baseCtx.result.living) && baseCtx.result.living > 0);

 // Successful trial: living +10
 const okTrial = evaluateTrial(lib, house, baseCtx, actions[2], cache);
 assert.equal(okTrial.ok, true);
 assert.equal(okTrial.action, 3);
 assert.ok(okTrial.result.living > baseCtx.result.living);
 assert.ok(Number.isFinite(okTrial.ms));

 // Refused trial: standard -10 (light drops)
 const badTrial = evaluateTrial(lib, house, baseCtx, actions[0], cache);
 assert.equal(badTrial.ok, false);
 assert.equal(badTrial.action, 1);
 assert.ok(badTrial.reason.includes('свет'));

 // Off-grid action -> caught by checkGrid as expected refusal
 const offGrid = evaluateTrial(lib, house, baseCtx, {id: 99, living: 3, standard: 0, shift: 0}, cache);
 assert.equal(offGrid.ok, false);
 assert.match(offGrid.reason, /сетк/i);

 // Bug in action (TypeError) must NOT be swallowed as refusal
 assert.throws(() => evaluateTrial(lib, house, baseCtx, null, cache), TypeError);

 // Instrumental error: missing living lux in study must throw TypeError, not ok:false
 const stubCache = study => ({has: () => true, get: () => ({study})});
 const missingLiving = {
  floors: [{floor: 1, lights: [], sight: []}],
  light: baseCtx.rec.light,
  privateRays: baseCtx.rec.privateRays,
  observers: baseCtx.observers,
 };
 assert.throws(() => evaluateTrial(lib, house, baseCtx, actions[2], stubCache(missingLiving)), TypeError);

 // Instrumental error: non-finite observers must throw TypeError, not ok:false
 const goodLights = Object.entries(baseCtx.rec.lux).map(([id, lux]) => ({id, lux}));
 const nanObservers = {
  floors: [{floor: 1, lights: goodLights, sight: []}],
  light: baseCtx.rec.light,
  privateRays: baseCtx.rec.privateRays,
  observers: NaN,
 };
 assert.throws(() => evaluateTrial(lib, house, baseCtx, actions[2], stubCache(nanObservers)), TypeError);

 // Missing fixed on base must throw TypeError
 const noFixed = structuredClone(house);
 delete noFixed.project.input.fixed;
 assert.throws(() => evaluateBase(lib, noFixed, new Map()), TypeError);

 // Tampered audit.selected must fail base verification
 const tampered = structuredClone(house);
 tampered.audit.selected.privateRays += 1;
 assert.throws(() => evaluateBase(lib, tampered, new Map()), assert.AssertionError);
});

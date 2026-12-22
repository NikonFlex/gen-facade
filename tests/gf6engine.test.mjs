import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {DEFAULT_SITE} from '../tools/hybrid/gf5/measure.mjs';
import {resolve} from 'node:path';
import {createEngine, guardGf6, isRefusalError} from '../tools/hybrid/gf6/engine.mjs';
import {
 PRIMITIVES,
 applyDeltas,
 buildMenu,
 computeDeltas,
 selectTargets,
} from '../tools/hybrid/gf6/primitives.mjs';

const H01_DIR = resolve('outputs/series441/source/houses/h01');
const local = {skip: existsSync(H01_DIR) && existsSync(DEFAULT_SITE) ? false : 'Нужны серия 441 и Studio 3.7'};

function syntheticHouse() {
 const project = {
  input: {
   level: 3.0,
   plot: {streets: {front: [0]}},
   roles: ['street', 'side', 'garden', 'side'],
   rooms: [
    {id: '1-1', use: 'bedroom', wall: 0, floor: 1, from: 0, to: 5},
    {id: '1-2', use: 'bedroom', wall: 1, floor: 1, from: 0, to: 5},
    {id: '1-1', use: 'bedroom', wall: 3, floor: 1, from: 0, to: 4},
    {id: '1-3', use: 'living', wall: 2, floor: 1, from: 0, to: 6},
    {id: '1-4', use: 'living', wall: 2, floor: 1, from: 6, to: 10},
    {id: '1-5', use: 'bath', wall: 0, floor: 1, from: 5, to: 7},
   ],
   fixed: [
    [
     {kind: 'window', u: 2.5, width: 1.4, b: 0.95, t: 2.3},
     {kind: 'entry', u: 5.5, width: 0.9, b: 0, t: 2.4},
     {kind: 'window', u: 6.2, width: 0.8, b: 1.5, t: 2.4},
    ],
    [{kind: 'window', u: 2.5, width: 1.4, b: 0.95, t: 2.3}],
    [
     {kind: 'window', u: 3.0, width: 2.0, b: 0.3, t: 2.3},
     {kind: 'window', u: 8.0, width: 2.0, b: 0.3, t: 2.3},
    ],
    [{kind: 'window', u: 2.0, width: 1.4, b: 0.95, t: 2.3}],
   ],
  },
 };
 const plan = {
  pts: [[0, 0], [10, 0], [10, 6], [0, 6]],
 };
 const baseResult = {
  lux: {'1-1': 250, '1-2': 240, '1-3': 300, '1-4': 300},
  rays: {'1-1': 4, '1-2': 4},
 };
 return {project, plan, baseResult};
}

test('primitives: 10 постоянных примитивов 0..9, выбор целей и tie-breakers', () => {
 assert.equal(PRIMITIVES.length, 10);
 assert.deepEqual(
  PRIMITIVES.map(p => p.id),
  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
 );
 const {project, plan, baseResult} = syntheticHouse();
 const targets = selectTargets(project, plan, baseResult);
 // rays tie (1-1 vs 1-2 both 4) -> roomId asc -> 1-1; 1-1 has wall 0 (street) and wall 3 (side) -> wall 0 first
 assert.deepEqual(
  {wall: targets.bedroomWindow.wall, index: targets.bedroomWindow.index, roomId: targets.bedroomWindow.roomId},
  {wall: 0, index: 0, roomId: '1-1'},
 );
 // lux tie (1-3 vs 1-4 both 300) -> roomId asc -> 1-3 -> wall 2, index 0
 assert.deepEqual(
  {wall: targets.livingWindow.wall, index: targets.livingWindow.index, roomId: targets.livingWindow.roomId},
  {wall: 2, index: 0, roomId: '1-3'},
 );
 assert.equal(targets.livingWindows.length, 2);
});

test('primitives: абсолютная семантика от базы, совместимость width/shift, перезапись и no-op', () => {
 const {project, plan, baseResult} = syntheticHouse();
 const targets = selectTargets(project, plan, baseResult);
 const snap = JSON.stringify(project);

 // [2, 0]: +10 then +30 on living -> absolute +30 (not +40)
 const s1 = computeDeltas(targets, [2, 0]);
 assert.equal(s1.lastHasTarget, true);
 assert.equal(s1.lastChanged, 2);
 const p1 = applyDeltas(project, s1.deltas);
 assert.equal(JSON.stringify(project), snap);
 assert.equal(p1.input.fixed[2][0].width, 2.3);
 assert.equal(p1.input.fixed[2][1].width, 2.3);
 // doors & bath untouched
 assert.deepEqual(p1.input.fixed[0][1], project.input.fixed[0][1]);
 assert.deepEqual(p1.input.fixed[0][2], project.input.fixed[0][2]);

 // [2, 7]: width +10 on living AND shift -20 on livingWindow (compatible!)
 const s2 = computeDeltas(targets, [2, 7]);
 const p2 = applyDeltas(project, s2.deltas);
 assert.equal(p2.input.fixed[2][0].width, 2.1);
 assert.equal(p2.input.fixed[2][0].u, 2.8);
 assert.equal(p2.input.fixed[2][1].width, 2.1);
 assert.equal(p2.input.fixed[2][1].u, 8.0);

 // [5, 6]: bedroom shift -20 then +20 -> absolute +20 (replaces -20)
 const s3 = computeDeltas(targets, [5, 6]);
 const p3 = applyDeltas(project, s3.deltas);
 assert.equal(p3.input.fixed[0][0].u, 2.7);

 // [2, 9]: 9 sets livingWindow width=+10, which is already +10 -> no change!
 const s4 = computeDeltas(targets, [2, 9]);
 assert.equal(s4.lastChanged, 0);

 // Menu after [2]: items 2 and 9 have affected=0 and risk=true
 const menu = buildMenu(project, targets, computeDeltas(targets, [2]).deltas);
 assert.equal(menu.length, 10);
 assert.equal(menu[2].affected, 0);
 assert.equal(menu[2].risk, true);
 assert.equal(menu[9].affected, 0);
 assert.equal(menu[9].risk, true);
 assert.equal(menu[0].affected, 2);
});

test('primitives: отрицательный margin и risk при выходе за край комнаты или отсутствии цели', () => {
 const {project, plan, baseResult} = syntheticHouse();
 // Squeeze bedroom room 1-1 to [1.7, 3.3] so shifting by -40cm pushes left edge outside room
 project.input.rooms[0].from = 1.7;
 project.input.rooms[0].to = 3.3;
 const targets = selectTargets(project, plan, baseResult);
 const menu = buildMenu(project, targets, new Map());
 // window u=2.5, width=1.4 -> edges [1.8, 3.2]; shift -40cm -> [1.4, 2.8], left margin = 1.4 - 1.7 = -30 cm
 assert.equal(menu[3].margin, -30);
 assert.equal(menu[3].risk, true);

 // House without any bedroom -> targets.bedroomWindow is null -> risk=true, affected=0
 const noBed = syntheticHouse();
 noBed.project.input.rooms = noBed.project.input.rooms.map(r =>
  r.use === 'bedroom' ? {...r, use: 'kitchen'} : r,
 );
 noBed.baseResult.rays = {};
 const tNoBed = selectTargets(noBed.project, noBed.plan, noBed.baseResult);
 assert.equal(tNoBed.bedroomWindow, null);
 const mNoBed = buildMenu(noBed.project, tNoBed, new Map());
 for (const id of [3, 4, 5, 6]) {
  assert.equal(mNoBed[id].affected, 0);
  assert.equal(mNoBed[id].risk, true);
  assert.equal(mNoBed[id].room, '');
 }
 assert.equal(computeDeltas(tNoBed, [3]).lastHasTarget, false);
});

test('guardGf6: дополнительно проверяет свет каждой комнаты >=95% и лучи каждой спальни <=базы', () => {
 const base = {
  light: 200,
  privateRays: 5,
  axes: 1,
  counts: [8, 4, 8],
  checks: [0, 0, 0],
  codes: [10],
  applied: [10, 20],
  outlets: 1,
  lux: {'1-1': 200, '1-2': 400},
  rays: {'1-1': 3, '1-3': 2},
 };
 assert.deepEqual(guardGf6(base, {...base}), []);
 // Non-minimal room 1-2 drops from 400 to 370 (< 95% = 380) even though min light is still 200
 const dimRoom = {...base, lux: {'1-1': 200, '1-2': 370}};
 assert.ok(guardGf6(base, dimRoom).length > 0);
 // Room 1-2 at 385 (>= 95%) passes
 const okRoom = {...base, lux: {'1-1': 200, '1-2': 385}};
 assert.deepEqual(guardGf6(base, okRoom), []);
 // Bedroom 1-3 rays rise 2->3 while 1-1 drops 3->2 (total privateRays still 5) -> must fail!
 const swapRays = {...base, rays: {'1-1': 2, '1-3': 3}};
 assert.ok(guardGf6(base, swapRays).length > 0);
});

test('engine: реальный дом series441/h01 (train) — база, валидная правка, повтор, отказ каталога и ошибки', local, () => {
 const engine = createEngine();
 const baseResp = engine.handle({dir: H01_DIR, id: 'series441-h01', edits: []});
 assert.equal(baseResp.ok, true);
 assert.equal(baseResp.menu.length, 10);
 assert.deepEqual(
  baseResp.menu.map(m => m.id),
  [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
 );
 for (const item of baseResp.menu) {
  assert.equal(typeof item.label, 'string');
  assert.ok(item.label.length > 0);
  assert.equal(typeof item.room, 'string');
  assert.ok(Number.isFinite(item.margin));
  assert.ok(Number.isInteger(item.affected) && item.affected >= 0);
  assert.equal(typeof item.risk, 'boolean');
 }
 // On h01 there are 3 window sizes; edit 9 changes only 1 of 3 living windows -> 4th size -> risk=true
 assert.equal(baseResp.menu[9].risk, true);
 const r9 = engine.handle({dir: H01_DIR, id: 'series441-h01', edits: [9]});
 assert.equal(r9.ok, false);
 assert.equal(typeof r9.reason, 'string');

 // Edit 2: all living windows +10 cm -> succeeds, living lux rises
 const r2 = engine.handle({dir: H01_DIR, id: 'series441-h01', edits: [2]});
 assert.equal(r2.ok, true);
 assert.ok(r2.result.living > baseResp.result.living);
 assert.equal(r2.menu[2].risk, true);
 assert.equal(r2.menu[2].affected, 0);

 // Repeat [2, 2] -> no change -> refusal
 const r22 = engine.handle({dir: H01_DIR, id: 'series441-h01', edits: [2, 2]});
 assert.equal(r22.ok, false);

 // Instrumental error: invalid digit must throw TypeError (not ok:false)
 assert.throws(() => engine.handle({dir: H01_DIR, id: 'series441-h01', edits: [10]}), TypeError);
 assert.throws(() => engine.handle({dir: H01_DIR, id: 'series441-h01', edits: ['2']}), TypeError);
});

test('engine CLI: stdin/stdout JSONL и ненулевой код при инструментальной ошибке', local, () => {
 const input =
  [
   JSON.stringify({dir: H01_DIR, id: 'series441-h01', edits: []}),
   JSON.stringify({dir: H01_DIR, id: 'series441-h01', edits: [2]}),
   JSON.stringify({dir: H01_DIR, id: 'series441-h01', edits: [2, 2]}),
  ].join('\n') + '\n';
 const run = spawnSync(process.execPath, ['tools/hybrid/gf6/engine.mjs'], {
  input,
  encoding: 'utf8',
 });
 assert.equal(run.status, 0, run.stderr);
 const lines = run.stdout.trim().split('\n');
 assert.equal(lines.length, 3);
 const [a, b, c] = lines.map(l => JSON.parse(l));
 assert.equal(a.ok, true);
 assert.equal(b.ok, true);
 assert.equal(c.ok, false);

 // Bad JSON -> non-zero exit code
 const bad = spawnSync(process.execPath, ['tools/hybrid/gf6/engine.mjs'], {
  input: '{not-json\n',
  encoding: 'utf8',
 });
 assert.notEqual(bad.status, 0);
 assert.ok(bad.stderr.length > 0);
});

test('isRefusalError: не подавляет инструментальные ошибки check31 и TypeError', () => {
 assert.equal(isRefusalError(new Error('Отступ от угла')), true);
 assert.equal(isRefusalError(new Error('Неконечное число в геометрии дома')), false);
 assert.equal(isRefusalError(new Error('Некорректный лист SVG')), false);
 assert.equal(isRefusalError(new TypeError('Неконечное число: result.living')), false);
 assert.equal(isRefusalError(new RangeError('boom')), false);
});

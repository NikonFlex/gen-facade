import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {critique, graph} from '../tools/hybrid/gf861/v2/graph.mjs';

const readJson = file => JSON.parse(readFileSync(file, 'utf8'));
const panel = readJson('outputs/gf861/panel.json');
const getHouse = id => {
 const house = panel.houses.find(h => h.id === id);
 assert.ok(house, `Нет дома ${id} в panel.json`);
 return house;
};

test('graph: p01, p03, p07 содержат все комнаты, ориентации, проекции соседей и 1 baseline generate', () => {
 for (const id of ['p01', 'p03', 'p07']) {
  const house = getHouse(id);
  const g = graph(lib, house);
  assert.equal(g.outline, house.outline);
  assert.equal(g.floors, house.project.input.floors);
  assert.equal(g.azimuth, house.project.input.plot.front);
  assert.equal(g.baseline.calls, 1, `${id}: должен быть ровно 1 generate`);
  assert.ok(['catalogue', 'raw', 'failed'].includes(g.baseline.source));
  assert.deepEqual(g.baseline.settings, {composition: 'balanced', rhythm: 'regular', order: 'observe'});
  assert.equal(typeof g.baseline.reason, 'string');
  assert.deepEqual(g.doors, house.doors);
  assert.deepEqual(g.neighbours, house.project.input.neighbours);

  const expectedRoomIds = house.plan.floors.flatMap(f => f.rooms.map(r => r.id));
  assert.equal(g.rooms.length, expectedRoomIds.length, `${id}: должны присутствовать все комнаты включая внутренние`);
  for (const rid of expectedRoomIds) {
   assert.ok(g.rooms.some(r => r.id === rid), `${id}: потеряна комната ${rid}`);
  }
  const baselineWinCount = g.rooms.reduce((s, r) => s + r.walls.reduce((a, w) => a + w.windows.length, 0), 0);
  if (g.baseline.source !== 'failed') assert.ok(baselineWinCount > 0, `${id}: baseline должен вернуть окна`);

  assert.equal(g.walls.length, house.doors.length);
  assert.equal(g.walls[0].orientation, 'street', `${id}: стена 0 смотрит на улицу (y<0)`);
  for (const w of g.walls) {
   assert.ok(['street', 'garden', 'side'].includes(w.orientation));
   assert.ok(w.length > 0);
   assert.ok(Array.isArray(w.neighbours));
  }
  for (const r of g.rooms) {
   assert.ok(Number.isFinite(r.area) && r.area > 0);
   assert.equal(r.center.length, 2);
   assert.equal(r.box.length, 4);
   for (const rw of r.walls) {
    assert.ok(['street', 'garden', 'side'].includes(rw.orientation));
    assert.ok(rw.to > rw.from);
    assert.ok(Math.abs(rw.length - (rw.to - rw.from)) < 1e-5);
    assert.ok(Array.isArray(rw.neighbours));
    for (const [ord, win] of rw.windows.entries()) {
     assert.equal(win.ordinal, ord);
     for (const k of ['u', 'width', 'b', 't']) assert.ok(Number.isFinite(win[k]));
    }
   }
  }
 }
});

test('graph: точные проекции соседей по внешней нормали на p01, p03, p07', () => {
 const g01 = graph(lib, getHouse('p01'));
 assert.deepEqual(g01.walls[0].neighbours, []);
 assert.deepEqual(g01.walls[1].neighbours, ['C']);
 assert.deepEqual(g01.walls[2].neighbours, ['B']);
 assert.deepEqual(g01.walls[3].neighbours, []);
 const r14 = g01.rooms.find(r => r.id === '1-4');
 assert.deepEqual(r14.walls.find(w => w.wall === 0).neighbours, []);
 assert.deepEqual(r14.walls.find(w => w.wall === 1).neighbours, ['C']);
 const r16 = g01.rooms.find(r => r.id === '1-6');
 assert.deepEqual(r16.walls.find(w => w.wall === 1).neighbours, ['C']);
 assert.deepEqual(r16.walls.find(w => w.wall === 2).neighbours, ['B']);

 const g03 = graph(lib, getHouse('p03'));
 assert.deepEqual(g03.walls[0].neighbours, []);
 assert.ok(g03.walls.some(w => w.orientation === 'garden' && w.neighbours.includes('B')));
 assert.ok(!g03.walls.some(w => w.orientation === 'side' && w.neighbours.includes('B')));

 const g07 = graph(lib, getHouse('p07'));
 assert.deepEqual(g07.walls[1].neighbours, ['C']);
 assert.deepEqual(g07.walls[2].neighbours, ['B']);
 assert.deepEqual(g07.walls[0].neighbours, []);
 assert.deepEqual(g07.walls[3].neighbours, []);
});

test('critique: компактный паспорт для ok и отказного trial из p01 без вызовов движка', () => {
 const house = getHouse('p01');
 const raw = readJson('outputs/gf861/raw/p01.json');
 const privTask = raw.tasks.find(t => t.brief === 'private' && t.trials.some(x => x.result?.ok));
 assert.ok(privTask);
 const okTrial = privTask.trials.find(x => x.result?.ok);
 const cOk = critique(house, okTrial);

 assert.equal(cOk.slot, okTrial.slot);
 assert.equal(cOk.ok, true);
 assert.equal(cOk.eligible, okTrial.eligible);
 assert.equal(cOk.full, okTrial.full);
 assert.equal(cOk.score, okTrial.score);
 assert.ok(cOk.failed.includes('privateStreet'));
 assert.ok(cOk.failed.includes('privateNeighbours'));
 assert.deepEqual(cOk.refusalCodes, []);

 const b14 = cOk.rooms.find(r => r.id === '1-4');
 assert.equal(b14.streetWall, 0);
 assert.ok(Number.isFinite(b14.rays201));
 assert.ok(Number.isFinite(b14.lux));
 assert.ok(b14.windows.length > 0);
 for (const w of b14.windows) {
  for (const k of ['wall', 'ordinal', 'u', 'width', 'b', 't']) assert.ok(k in w);
 }
 // У 201 луча входная стена 0 для всех спален, даже без окна на стене 0.
 const b16 = cOk.rooms.find(r => r.id === '1-6');
 assert.equal(b16.streetWall, 0);
 const nonBed = cOk.rooms.find(r => r.type !== 'bedroom');
 assert.equal(nonBed.streetWall, null);

 assert.deepEqual(
  Object.keys(cOk.gates).sort(),
  ['aligned', 'living', 'other', 'proportions', 'rhythm', 'street'],
 );
 assert.ok(Array.isArray(cOk.failedGates));
 assert.ok(Array.isArray(cOk.failedChecks));
 assert.ok(cOk.neighbourConflicts.length > 0, 'У спален p01 должны быть зафиксированы конфликты с соседями');
 for (const conflict of cOk.neighbourConflicts) {
  assert.ok(['B', 'C'].includes(conflict.neighbourId));
  assert.ok(conflict.angle >= 0, 'Отрицательные углы не должны попадать в конфликты');
  assert.ok(Number.isInteger(conflict.wall));
  assert.ok(Number.isInteger(conflict.ordinal));
  assert.equal(typeof conflict.direction, 'string');
  assert.ok(conflict.direction.length > 0);
 }
 assert.ok(cOk.skipped.every(s => Number.isInteger(s.id) && typeof s.reason === 'string'));

 // Проверка явных gates и порогов комнат при score=1 и eligible=false, плюс фильтрации angle < 0.
 const synth = structuredClone(okTrial);
 synth.score = 1;
 synth.eligible = false;
 synth.full = false;
 synth.checks = {simpleRoof: true};
 synth.gates = {living: false, other: false, street: false, aligned: true, rhythm: false, proportions: false};
 synth.result.lux = {...synth.result.lux, '1-5': 120, '1-2': 80};
 synth.result.rays201 = {...synth.result.rays201, '1-4': 55};
 synth.result.neighbourWindows = synth.result.neighbourWindows.map((nw, i) => (
  i === 0
   ? {...nw, first: {id: 'Z', distance: 40, angle: -2.5}, own: false}
   : {...nw, first: null}
 ));
 const cSynth = critique(house, synth);
 assert.equal(cSynth.score, 1);
 assert.equal(cSynth.eligible, false);
 assert.deepEqual(cSynth.failedGates, ['living', 'other', 'street', 'rhythm', 'proportions']);
 for (const g of ['living', 'other', 'street', 'rhythm', 'proportions']) {
  assert.ok(cSynth.failed.includes(`gate:${g}`), `failed должен явно включать gate:${g}`);
 }
 assert.deepEqual(cSynth.neighbourConflicts, [], 'Окно с angle < 0 не является конфликтом');
 assert.ok(cSynth.rooms.find(r => r.id === '1-5').failed.includes('living<150'));
 assert.ok(cSynth.rooms.find(r => r.id === '1-2').failed.includes('kitchen<100'));
 assert.ok(cSynth.rooms.find(r => r.id === '1-4').failed.includes('bedroom>47/201'));
 assert.ok(cSynth.directions.length >= 5, 'Даже при score=1 и eligible=false должны быть текстовые пояснения по каждому failed gate');

 // Проверка совета для wide (split не сужает окно) и всех направлений modern/classic.
 const styleTrial = structuredClone(okTrial);
 styleTrial.gates = {living: true, other: true, street: true, aligned: true, rhythm: true, proportions: true};
 styleTrial.checks = {
  wide: false,
  simpleRoof: false,
  modernMaterial: false,
  noColumns: false,
  pilasters: false,
  cornice: false,
  classicMaterial: false,
 };
 const cStyle = critique(house, styleTrial);
 const joined = cStyle.directions.join('\n');
 assert.ok(!/уберите split,\s*сужающий/i.test(joined), 'split не сужает окно — совет не должен это утверждать');
 for (const key of ['simpleRoof', 'modernMaterial', 'noColumns', 'pilasters', 'cornice', 'classicMaterial']) {
  assert.ok(cStyle.failedChecks.includes(key));
 }
 assert.ok(cStyle.directions.length >= 7, 'Для каждого из 7 проваленных проверок должно быть своё направление');

 // Сопоставление neighbourWindows с windows по индексам при перестановке порядка u и по всем ok-trial p01/p03/p07.
 const reordered = structuredClone(okTrial);
 const w0 = reordered.result.windows[0];
 const w1 = reordered.result.windows[1];
 reordered.result.windows = [
  {...w0, room: '1-4', wall: 0, floor: 1, u: 4.5},
  {...w1, room: '1-4', wall: 0, floor: 1, u: 1.5},
 ];
 reordered.result.neighbourWindows = [
  {wall: 0, index: 0, floor: 1, room: '1-4', use: 'bedroom', first: {id: 'N_RIGHT', distance: 10, angle: 5}, own: false},
  {wall: 0, index: 1, floor: 1, room: '1-4', use: 'bedroom', first: {id: 'N_LEFT', distance: 12, angle: 7}, own: false},
 ];
 const cRe = critique(house, reordered);
 const r14Wins = cRe.rooms.find(r => r.id === '1-4').windows;
 assert.equal(r14Wins[0].ordinal, 0);
 assert.equal(r14Wins[0].u, 1.5);
 assert.equal(r14Wins[0].neighbour, 'N_LEFT');
 assert.equal(r14Wins[1].ordinal, 1);
 assert.equal(r14Wins[1].u, 4.5);
 assert.equal(r14Wins[1].neighbour, 'N_RIGHT');

 for (const hid of ['p01', 'p03', 'p07']) {
  const h = getHouse(hid);
  const hRaw = readJson(`outputs/gf861/raw/${hid}.json`);
  for (const task of hRaw.tasks) {
   for (const tr of task.trials) {
    if (!tr.result?.ok) continue;
    assert.equal(tr.result.windows.length, tr.result.neighbourWindows.length, `${hid}/${task.brief}/${tr.slot}`);
    tr.result.windows.forEach((w, i) => {
     const nw = tr.result.neighbourWindows[i];
     assert.equal(w.wall, nw.wall);
     assert.equal(w.room, nw.room);
     assert.equal(w.floor, nw.floor);
    });
    const crit = critique(h, tr);
    assert.equal(crit.ok, true);
   }
  }
 }

 const failTrial = raw.tasks.flatMap(t => t.trials).find(x => x.result && !x.result.ok);
 assert.ok(failTrial);
 const cFail = critique(house, failTrial);
 assert.equal(cFail.ok, false);
 assert.equal(cFail.eligible, false);
 assert.equal(cFail.full, false);
 assert.equal(cFail.score, failTrial.score);
 assert.ok(cFail.refusalCodes.length > 0);
 assert.equal(cFail.reason, failTrial.result.reason);
 assert.ok(cFail.directions.length > 0);
 assert.ok(cFail.failed.length > 0);

 const withInternal = structuredClone(house);
 withInternal.plan.floors[0].rooms.push({
  id: '1-99',
  name: 'Кладовая',
  use: 'storage',
  box: [4, 4, 6, 6],
  center: [5, 5],
  area: 4,
 });
 const gInternal = graph(lib, withInternal);
 const internalRoom = gInternal.rooms.find(r => r.id === '1-99');
 assert.ok(internalRoom, 'внутренняя комната должна попадать в graph.rooms');
 assert.deepEqual(internalRoom.walls, []);
 const cInternal = critique(withInternal, okTrial);
 const critInternal = cInternal.rooms.find(r => r.id === '1-99');
 assert.ok(critInternal, 'внутренняя комната должна попадать в critique.rooms');
 assert.deepEqual(critInternal.windows, []);
});

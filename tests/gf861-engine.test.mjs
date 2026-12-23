import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import test from 'node:test';
import {diagnose} from '../tools/hybrid/fresh/arch34/facadeStudy.mjs';
import {checkGrid} from '../tools/hybrid/fresh/arch37/catalogue.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {profiles21, variants21} from '../tools/hybrid/fresh/synth/styles21.mjs';
import {visibility} from '../tools/hybrid/gf11/visibility.mjs';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {compile, refine} from '../tools/hybrid/gf861/engine/index.mjs';

const SERIES_DIR = 'outputs/series441/source/houses';
const readJson = file => JSON.parse(readFileSync(file, 'utf8'));

function loadHouse(id) {
 const dir = join(SERIES_DIR, id);
 const rawProject = readJson(join(dir, 'project.json'));
 const plan = readJson(join(dir, 'plan.json'));
 const card = readJson(join(dir, 'card.json'));
 const originalFixed = rawProject.input.fixed;
 const doors = originalFixed.map(row => row.filter(o => o.kind !== 'window'));
 const project = structuredClone(rawProject);
 project.input.fixed = null;
 return {id, outline: card.outline, project, plan, doors};
}

function baseProgram(house, overrides = {}) {
 const i = house.project.input;
 return {
  style: {id: 5, variant: null},
  decor: {items: [37, 45, 98, 109, 110], required: [], forbid: [21, 30, 35, 175], density: 4, families: {}, overrides: {}},
  finish: i.finish,
  bands: [],
  roof: {type: i.roof, form: i.gableForm ?? null},
  composition: i.composition,
  rhythm: i.rhythm,
  order: i.order,
  ops: [],
  ...overrides,
 };
}

function nativeProgram(house, overrides = {}) {
 const i = house.project.input;
 return {
  native: true,
  style: null,
  decor: structuredClone(i.decor),
  finish: i.finish,
  bands: structuredClone(i.bands ?? []),
  roof: {type: i.roof, form: i.gableForm ?? null, rise: i.rise, ridgeAt: i.ridgeAt, fold: i.fold},
  composition: i.composition,
  rhythm: i.rhythm,
  order: i.order,
  ops: [],
  ...overrides,
 };
}

function assertRefusal(result, expectedCode) {
 assert.equal(result.ok, false, `Ожидался отказ ${expectedCode}`);
 assert.equal(typeof result.calls, 'number');
 assert.ok(result.calls <= 2, `calls=${result.calls} > 2`);
 assert.equal(typeof result.reason, 'string');
 assert.ok(result.reason.length > 0);
 assert.ok(Array.isArray(result.diagnostics) && result.diagnostics.length > 0);
 for (const d of result.diagnostics) {
  assert.equal(typeof d.code, 'string');
  assert.equal(typeof d.direction, 'string');
  assert.ok(d.direction.length > 0);
 }
 if (expectedCode) {
  assert.ok(
   result.diagnostics.some(d => d.code === expectedCode),
   `Ожидался код ${expectedCode}, получены: ${result.diagnostics.map(d => d.code).join(',')}`,
  );
 }
}

test('compile возвращает полный контракт, ровно 2 generate, хэш SVG и паритет lux/rays201', () => {
 const house = loadHouse('h01');
 const res = compile(lib, house, nativeProgram(house));
 assert.equal(res.ok, true, res.reason);
 assert.equal(res.calls, 2);
 assert.equal(res.project.version, '2.5');
 assert.ok(Array.isArray(res.project.input.fixed));
 assert.equal(res.project.input.lightGoal, null);
 assert.equal(res.project.input.roofView, null);
 assert.equal(res.project.input.daylight, null);
 assert.equal(res.project.input.viewStudy, null);
 assert.ok(res.svg.startsWith('<svg') && res.svg.endsWith('</svg>'));
 assert.equal(res.hash, createHash('sha256').update(res.svg).digest('hex'));
 assert.ok(Array.isArray(res.applied) && res.applied.every(Number.isInteger));
 assert.ok(Array.isArray(res.skipped) && res.skipped.every(Number.isInteger));
 assert.ok(Array.isArray(res.log));
 assert.ok(res.windows.length > 0);
 for (const w of res.windows) {
  for (const k of ['room', 'floor', 'wall', 'u', 'width', 'b', 't']) assert.ok(k in w);
 }
 checkGrid(res.project.input.fixed);

 const h = generate(lib, structuredClone(res.project.input));
 const study = diagnose(h, house.plan, new Map());
 const expectedLux = Object.fromEntries(study.floors.flatMap(f => (f.lights ?? []).map(p => [p.id, p.lux])));
 const expectedRays = visibility(h, house.plan, 201);
 assert.deepEqual(res.lux, expectedLux);
 assert.deepEqual(res.rays201, expectedRays);
});

test('native:true B0 без levelled, а обычный режим выравнивает верх окон', () => {
 const house = loadHouse('h01');
 const nat = compile(lib, house, nativeProgram(house));
 const lvl = compile(lib, house, {
  ...nativeProgram(house),
  native: false,
  style: {id: 5, variant: null},
  decor: structuredClone(house.project.input.decor),
 });
 assert.equal(nat.ok, true, nat.reason);
 assert.equal(lvl.ok, true, lvl.reason);
 const heads = rows => [...new Set(rows.map(w => +(w.t - (w.floor - 1) * house.project.input.level).toFixed(4)))];
 assert.ok(heads(nat.windows).length > 1, 'В штатном h01 высоты верха различаются (гостиная/санузел)');
 assert.equal(heads(lvl.windows).length, 1, 'С levelled верх окон выровнен в одну линию');
});

test('native:true запрещает ops, а style:null запрещён вне native', () => {
 const house = loadHouse('h01');
 assertRefusal(
  compile(lib, house, nativeProgram(house, {ops: [{room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift', dx: 0.4}]})),
  'OP_NATIVE_FORBIDDEN',
 );
 assertRefusal(
  compile(lib, house, baseProgram(house, {style: null})),
  'STYLE_NULL_NON_NATIVE',
 );
});

test('style.variant заменяет основной рецепт, а не объединяется с ним', () => {
 const house = loadHouse('h34');
 const main = profiles21.find(p => p.id === 15);
 const variant = variants21.find(v => v.id === 15);
 const res = compile(
  lib,
  house,
  baseProgram(house, {
   style: {id: 15, variant: variant.label},
   decor: {items: [42], required: [], forbid: [], density: 4, families: {}, overrides: {}},
  }),
 );
 assert.equal(res.ok, true, res.reason);
 const items = res.project.input.decor.items;
 for (const id of variant.items) assert.ok(items.includes(id), `Нет кода варианта ${id}`);
 assert.ok(items.includes(42), 'Пользовательский код 42 должен сохраняться');
 for (const id of main.items) {
  if (!variant.items.includes(id) && id !== 42) {
   assert.ok(!items.includes(id), `Код основного рецепта ${id} не должен подмешиваться к варианту`);
  }
 }
 assertRefusal(compile(lib, house, baseProgram(house, {style: {id: 15, variant: 'Несуществующий вариант'}})), 'UNKNOWN_STYLE_VARIANT');
 assertRefusal(compile(lib, house, baseProgram(house, {style: {id: 99, variant: null}})), 'UNKNOWN_STYLE');
});

test('составная вальма (hip вне bar) работает со светом и 201 лучом без скрытых сборок', () => {
 for (const id of ['h07', 'h08']) {
  const house = loadHouse(id);
  const res = compile(lib, house, nativeProgram(house, {roof: {type: 'hip', form: null}}));
  assert.equal(res.ok, true, `${id}: ${res.reason}`);
  assert.equal(res.calls, 2);
  assert.equal(res.project.input.gableForm, 'compound');
  for (const f of house.plan.floors) {
   for (const r of f.rooms) {
    if (['living', 'kitchen', 'bedroom'].includes(r.use)) {
     assert.ok(Number.isFinite(res.lux[r.id]), `${id}: нет lux для ${r.id}`);
    }
    if (r.use === 'bedroom') {
     assert.ok(Number.isFinite(res.rays201[r.id]), `${id}: нет rays201 для ${r.id}`);
    }
   }
  }
 }
 const bar = loadHouse('h03');
 const hipBar = compile(lib, bar, baseProgram(bar, {roof: {type: 'hip', form: null}}));
 assert.equal(hipBar.ok, true, hipBar.reason);
 assert.equal(hipBar.project.input.gableForm, null);
});

test('ops[room,floor,wall,ordinal]: split, shift, remove и явные отказы', () => {
 const house = loadHouse('h01');
 const baseline = compile(lib, house, baseProgram(house));
 assert.equal(baseline.ok, true, baseline.reason);
 const target = baseline.windows.find(w => w.room === '1-4' && w.wall === 0 && w.floor === 1);
 assert.ok(target);

 const shifted = compile(lib, house, baseProgram(house, {
  ops: [{room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift', dx: -0.4}],
 }));
 assert.equal(shifted.ok, true, shifted.reason);
 const moved = shifted.windows.find(w => w.room === '1-4' && w.wall === 0 && w.floor === 1);
 assert.ok(Math.abs(moved.u - (target.u - 0.4)) < 1e-6);

 assertRefusal(
  compile(lib, house, baseProgram(house, {ops: [{room: '1-4', floor: 1, wall: 0, ordinal: 99, op: 'shift', dx: 0.4}]})),
  'OP_TARGET_MISSING',
 );
 assertRefusal(
  compile(lib, house, baseProgram(house, {ops: [{room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'shift', dx: 0.25}]})),
  'INVALID_OP',
 );

 const h34 = loadHouse('h34');
 const base34 = compile(lib, h34, baseProgram(h34));
 assert.equal(base34.ok, true, base34.reason);
 const byKey = Map.groupBy(base34.windows, w => `${w.room}|${w.floor}|${w.wall}`);
 const splitCandidate = [...byKey.entries()].find(([, list]) => list.length === 1 && list[0].width * 2 + 0.9 <= 8);
 assert.ok(splitCandidate);
 const [room, floor, wall] = splitCandidate[0].split('|').map((v, i) => (i ? Number(v) : v));
 const splitRes = compile(lib, h34, baseProgram(h34, {
  ops: [{room, floor, wall, ordinal: 0, op: 'split'}],
 }));
 if (splitRes.ok) {
  assert.equal(splitRes.windows.filter(w => w.room === room && w.floor === floor && w.wall === wall).length, 2);
  const rmRes = compile(lib, h34, baseProgram(h34, {
   ops: [
    {room, floor, wall, ordinal: 0, op: 'split'},
    {room, floor, wall, ordinal: 1, op: 'remove'},
   ],
  }));
  assert.equal(rmRes.ok, true, rmRes.reason);
  assert.equal(rmRes.windows.filter(w => w.room === room && w.floor === floor && w.wall === wall).length, 1);
 }

 const singleRoom = base34.windows.find(w => base34.windows.filter(x => x.room === w.room).length === 1);
 assert.ok(singleRoom);
 assertRefusal(
  compile(lib, h34, baseProgram(h34, {
   ops: [{room: singleRoom.room, floor: singleRoom.floor, wall: singleRoom.wall, ordinal: 0, op: 'remove'}],
  })),
  'OP_GEOMETRY_CONFLICT',
 );
});

test('инвариант дверей и запреты на скрытый перебор, wings без крыльев, неверные bands', () => {
 const house = loadHouse('h01');
 const tampered = structuredClone(house);
 tampered.doors[0][0].u += 0.5;
 assertRefusal(compile(lib, tampered, nativeProgram(house)), 'DOOR_INVARIANT');

 assertRefusal(compile(lib, house, baseProgram(house, {finish: 'wings'})), 'ENGINE_REFUSAL');
 assertRefusal(compile(lib, house, baseProgram(house, {bands: [{wall: 0}]})), 'INVALID_BANDS');

 const withGoal = structuredClone(house);
 withGoal.project.input.lightGoal = {floor: 1, min: 100};
 assert.equal(compile(lib, withGoal, nativeProgram(withGoal)).ok, true);
});

test('21/30/35/175 при фиксированных проёмах не удаляются молча', () => {
 const bar = loadHouse('h03');
 const cutRes = compile(lib, bar, baseProgram(bar, {
  decor: {items: [21, 37], required: [], forbid: [], density: 4, families: {}, overrides: {}},
 }));
 assertRefusal(cutRes, 'DECOR_CUT_UNSUPPORTED');

 const reqRes = compile(lib, bar, baseProgram(bar, {
  decor: {items: [30, 35, 175], required: [30], forbid: [], density: 4, families: {}, overrides: {}},
 }));
 assertRefusal(reqRes, 'DECOR_REQUIRED_SKIPPED');

 const optRes = compile(lib, bar, baseProgram(bar, {
  decor: {items: [30, 35, 175, 37], required: [], forbid: [], density: 4, families: {}, overrides: {}},
 }));
 assert.equal(optRes.ok, true, optRes.reason);
 for (const id of [30, 35, 175]) {
  assert.ok(optRes.project.input.decor.items.includes(id), `Код ${id} тихо удалён из items`);
  assert.ok(!(optRes.project.input.decor.forbid ?? []).includes(id), `Код ${id} тихо добавлен в forbid`);
  assert.ok(optRes.skipped.includes(id), `Код ${id} должен быть в skipped`);
  assert.ok(optRes.log.some(r => r.id === id && r.status === 'skip'), `Код ${id} должен быть в log со status=skip`);
 }
});

test('hooks (onHouse/onStudy), neighbourWindows и refine для B0 (1 generate, без levelled)', () => {
 const house = loadHouse('h01');
 const prog = nativeProgram(house);
 let seenHouse = null;
 let seenStudy = null;
 const compiled = compile(lib, house, prog, {
  onHouse: h => { seenHouse = h; },
  onStudy: s => { seenStudy = s; },
 });
 assert.equal(compiled.ok, true, compiled.reason);
 assert.ok(seenHouse && Array.isArray(seenHouse.walls));
 assert.ok(seenStudy && seenStudy.layout && Array.isArray(seenStudy.floors));
 assert.ok(Array.isArray(compiled.neighbourWindows));
 assert.deepEqual(compiled.neighbourWindows, seenHouse.metrics.neighbours?.windows ?? []);

 let refHouse = null;
 let refStudy = null;
 const refined = refine(lib, house, prog, compiled.project.input.fixed, {
  onHouse: h => { refHouse = h; },
  onStudy: s => { refStudy = s; },
 });
 assert.equal(refined.ok, true, refined.reason);
 assert.equal(refined.calls, 1);
 assert.ok(refHouse && Array.isArray(refHouse.walls));
 assert.ok(refStudy && refStudy.layout === seenStudy.layout);
 assert.equal(refined.hash, compiled.hash);
 assert.deepEqual(refined.neighbourWindows, compiled.neighbourWindows);
 assert.deepEqual(refined.lux, compiled.lux);
 assert.deepEqual(refined.rays201, compiled.rays201);

 const badFixed = structuredClone(compiled.project.input.fixed);
 badFixed[0] = badFixed[0].filter(o => o.kind === 'window');
 assertRefusal(refine(lib, house, prog, badFixed), 'DOOR_INVARIANT');
});

test('house с input.fixed !== null отклоняется', () => {
 const dir = join(SERIES_DIR, 'h01');
 const project = readJson(join(dir, 'project.json'));
 const plan = readJson(join(dir, 'plan.json'));
 const card = readJson(join(dir, 'card.json'));
 const doors = project.input.fixed.map(row => row.filter(o => o.kind !== 'window'));
 const badHouse = {id: 'h01', outline: card.outline, project, plan, doors};
 assertRefusal(compile(lib, badHouse, baseProgram(badHouse)), 'INVALID_HOUSE');
});

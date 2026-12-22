import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdirSync, readFileSync, rmSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {
 ACTIONS,
 applyAction,
 gardenArea,
 measureHouseGf7,
} from '../tools/hybrid/gf7/engine.mjs';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {DEFAULT_SITE, loadHouse} from '../tools/hybrid/gf5/measure.mjs';
import {selectTargets} from '../tools/hybrid/gf6/primitives.mjs';

const OUT_DIR = resolve('outputs/gf7-engine-test');
const H01_DIR = resolve('outputs/series441/source/houses/h01');
const H03_DIR = resolve('outputs/series441/source/houses/h03');
const H06_DIR = resolve('outputs/series441/source/houses/h06');

function syntheticHouse() {
 const project = {
  input: {
   level: 3.0,
   plot: {streets: {front: [0]}},
   roles: ['street', 'side', 'garden', 'side'],
   rooms: [
    {id: '1-1', use: 'bedroom', wall: 0, floor: 1, from: 0, to: 5},
    {id: '1-2', use: 'living', wall: 1, floor: 1, from: 0, to: 6},
    {id: '1-3', use: 'living', wall: 2, floor: 1, from: 0, to: 10},
    {id: '2-1', use: 'living', wall: 2, floor: 2, from: 0, to: 10},
    {id: '1-4', use: 'bath', wall: 2, floor: 1, from: 10, to: 12},
   ],
   fixed: [
    [{kind: 'window', u: 2.5, width: 1.4, b: 0.95, t: 2.3}],
    [{kind: 'window', u: 3.0, width: 2.0, b: 0.3, t: 2.3}],
    [
     {kind: 'window', u: 3.0, width: 2.0, b: 0.3, t: 2.3},
     {kind: 'window', u: 3.0, width: 2.0, b: 3.3, t: 5.3},
     {kind: 'window', u: 11.0, width: 0.8, b: 1.5, t: 2.4},
    ],
    [],
   ],
  },
 };
 const plan = {pts: [[0, 0], [12, 0], [12, 6], [0, 6]]};
 const baseResult = {
  lux: {'1-1': 250, '1-2': 300, '1-3': 300, '2-1': 300},
  rays: {'1-1': 4},
 };
 return {project, plan, baseResult};
}

test('ACTIONS: 9 одиночных альтернатив 0..8 по контракту GF7', () => {
 assert.equal(ACTIONS.length, 9);
 assert.deepEqual(ACTIONS.map(a => a.id), [0, 1, 2, 3, 4, 5, 6, 7, 8]);
 assert.deepEqual(ACTIONS.slice(0, 3).map(a => a.dWidth), [30, 20, 10]);
 assert.deepEqual(ACTIONS.slice(3, 6).map(a => a.dShift), [40, -40, 20]);
 assert.equal(ACTIONS[6].target, 'livingGarden');
 assert.equal(ACTIONS[6].dWidth, 30);
 assert.equal(ACTIONS[6].dSill, 15);
 assert.equal(ACTIONS[7].target, 'livingAll');
 assert.equal(ACTIONS[7].dWidth, 20);
 assert.equal(ACTIONS[7].dSill, 15);
 assert.equal(ACTIONS[8].target, 'livingAll');
 assert.equal(ACTIONS[8].dWidth, 0);
 assert.equal(ACTIONS[8].dSill, 10);
});

test('gardenArea: считает сумму width*(t-b) окон гостиных на стенах roles==garden по всем этажам', () => {
 const {project} = syntheticHouse();
 // wall 2 has 2 living windows of 2.0 * 2.0 = 4.0 each; bath window excluded; wall 1 side excluded
 assert.equal(gardenArea(project), 8);

 // No garden walls -> 0
 const noGarden = structuredClone(project);
 noGarden.input.roles = ['street', 'side', 'side', 'side'];
 assert.equal(gardenArea(noGarden), 0);

 // Missing roles -> TypeError (instrumental error)
 const noRoles = structuredClone(project);
 delete noRoles.input.roles;
 assert.throws(() => gardenArea(noRoles), TypeError);
});

test('applyAction: не мутирует вход, учитывает requireGarden, лимит 15 см от пола, no-op и цели', () => {
 const {project, plan, baseResult} = syntheticHouse();
 const targets = selectTargets(project, plan, baseResult);
 const snap = JSON.stringify(project);

 // Action 6: only garden living windows (+30cm width, sill -15cm)
 const p6 = applyAction(project, targets, ACTIONS[6]);
 assert.equal(JSON.stringify(project), snap);
 assert.equal(p6.input.fixed[1][0].width, 2.0); // side wall untouched
 assert.equal(p6.input.fixed[1][0].b, 0.3);
 assert.equal(p6.input.fixed[2][0].width, 2.3); // floor 1 garden
 assert.equal(p6.input.fixed[2][0].b, 0.15);
 assert.equal(p6.input.fixed[2][1].width, 2.3); // floor 2 garden
 assert.equal(p6.input.fixed[2][1].b, 3.15);
 assert.equal(p6.input.fixed[2][2].width, 0.8); // bath untouched

 // Action 7: all living windows (+20cm width, sill -15cm)
 const p7 = applyAction(project, targets, ACTIONS[7]);
 assert.equal(p7.input.fixed[1][0].width, 2.2);
 assert.equal(p7.input.fixed[1][0].b, 0.15);
 assert.equal(p7.input.fixed[2][0].width, 2.2);
 assert.equal(p7.input.fixed[2][0].b, 0.15);

 // Action 8: all living windows (only sill -10cm)
 const p8 = applyAction(project, targets, ACTIONS[8]);
 assert.equal(p8.input.fixed[1][0].width, 2.0);
 assert.equal(p8.input.fixed[1][0].b, 0.2);

 // No garden windows -> actions 6/7/8 refuse with Error
 const noGarden = structuredClone(project);
 noGarden.input.roles = ['street', 'side', 'side', 'side'];
 const tNoG = selectTargets(noGarden, plan, baseResult);
 for (const id of [6, 7, 8]) {
  assert.throws(() => applyAction(noGarden, tNoG, ACTIONS[id]), err => err.constructor === Error);
 }

 // Sill below 15 cm from floor -> refuse with Error
 const lowSill = structuredClone(project);
 lowSill.input.fixed[2][0].b = 0.2;
 const tLow = selectTargets(lowSill, plan, baseResult);
 assert.throws(() => applyAction(lowSill, tLow, ACTIONS[6]), err => err.constructor === Error);

 // No bedroom -> action 3 refuses with Error
 const noBed = structuredClone(project);
 noBed.input.rooms = noBed.input.rooms.map(r => (r.use === 'bedroom' ? {...r, use: 'kitchen'} : r));
 const tNoB = selectTargets(noBed, plan, {lux: baseResult.lux, rays: {}});
 assert.throws(() => applyAction(noBed, tNoB, ACTIONS[3]), err => err.constructor === Error);

 // Empty/no-op action -> refuse with Error
 assert.throws(
  () => applyAction(project, targets, {id: 99, label: 'noop', target: 'livingAll', dWidth: 0, dSill: 0, dShift: 0}),
  err => err.constructor === Error,
 );
});

test('measureHouseGf7 + CLI: реальные дома series441 h01, h03, h06 с записью в outputs/gf7-engine-test', () => {
 rmSync(OUT_DIR, {recursive: true, force: true});
 mkdirSync(OUT_DIR, {recursive: true});
 const {lib} = load(DEFAULT_SITE);

 // h01 via CLI
 const outH01 = join(OUT_DIR, 'h01.json');
 const run = spawnSync(process.execPath, ['tools/hybrid/gf7/engine.mjs', H01_DIR, outH01], {
  encoding: 'utf8',
 });
 assert.equal(run.status, 0, run.stderr);
 const dataH01 = JSON.parse(readFileSync(outH01, 'utf8'));
 assert.ok(dataH01.base?.project && dataH01.base?.result);
 assert.ok(Number.isFinite(dataH01.base.result.garden) && dataH01.base.result.garden > 0);
 assert.equal(dataH01.trials.length, 9);
 assert.deepEqual(dataH01.trials.map(t => t.id), [0, 1, 2, 3, 4, 5, 6, 7, 8]);
 for (const t of dataH01.trials) {
  assert.equal(typeof t.label, 'string');
  assert.equal(typeof t.ok, 'boolean');
  if (t.ok) {
   assert.ok(t.project && t.result);
   assert.ok(Number.isFinite(t.result.garden));
  } else {
   assert.equal(typeof t.reason, 'string');
   assert.ok(t.reason.length > 0);
  }
 }
 // On h01, action 6 edits 1 of 3 living windows (adds 4th catalogue size) -> refused
 assert.equal(dataH01.trials[6].ok, false);
 assert.match(dataH01.trials[6].reason, /типоразмеров/i);
 // Action 7 widens all living windows by +20cm (same corner failure as action 1)
 assert.equal(dataH01.trials[7].ok, false);
 assert.match(dataH01.trials[7].reason, /угол|угла/i);
 // Action 8 keeps width and lowers sill by 10cm on all living windows -> succeeds, garden area increases
 assert.equal(dataH01.trials[8].ok, true);
 assert.ok(dataH01.trials[8].result.garden > dataH01.base.result.garden);
 // Action 2 (+10cm width) matches GF6 action 2
 assert.equal(dataH01.trials[2].ok, true);
 assert.ok(dataH01.trials[2].result.living > dataH01.base.result.living);
 assert.ok(dataH01.trials[2].result.garden > dataH01.base.result.garden);
 // Action 4 (bedroom -40cm) matches GF6 action 3
 assert.equal(dataH01.trials[4].ok, true);
 assert.ok(dataH01.trials[4].result.privateRays < dataH01.base.result.privateRays);

 // Negative: tampered audit.selected must throw AssertionError (instrumental error)
 const tampered = structuredClone(loadHouse({id: 'h01', dir: H01_DIR}));
 tampered.audit.selected.privateRays += 1;
 assert.throws(() => measureHouseGf7(lib, tampered), assert.AssertionError);

 // Negative: missing roles must throw TypeError (instrumental error)
 const noRoles = structuredClone(loadHouse({id: 'h01', dir: H01_DIR}));
 delete noRoles.project.input.roles;
 assert.throws(() => measureHouseGf7(lib, noRoles), TypeError);

 // h03 has NO garden living windows -> base garden === 0, actions 6,7,8 refused
 const dataH03 = measureHouseGf7(lib, loadHouse({id: 'h03', dir: H03_DIR}));
 assert.equal(dataH03.base.result.garden, 0);
 for (const id of [6, 7, 8]) {
  assert.equal(dataH03.trials[id].ok, false);
  assert.match(dataH03.trials[id].reason, /сад/i);
 }

 // h06 has 2 floors, 2 living windows, both on garden walls
 const dataH06 = measureHouseGf7(lib, loadHouse({id: 'h06', dir: H06_DIR}));
 assert.ok(dataH06.base.result.garden > 0);
 assert.equal(dataH06.trials.length, 9);

 // Negative CLI case: missing dir -> non-zero exit code
 const bad = spawnSync(process.execPath, ['tools/hybrid/gf7/engine.mjs', '/nonexistent/dir', join(OUT_DIR, 'bad.json')], {
  encoding: 'utf8',
 });
 assert.notEqual(bad.status, 0);
 assert.ok(bad.stderr.length > 0);
});

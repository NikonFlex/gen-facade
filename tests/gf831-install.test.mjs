import {adjustedProject, checkAdjusted} from '../tools/hybrid/gf831/install.mjs';
import test from 'node:test';
import assert from 'node:assert/strict';

const {measure, projectFor} = await import('../tools/hybrid/gf829/data.mjs');
const {loadHouse} = await import('../tools/hybrid/gf5/measure.mjs');
const {findRoom} = await import('../tools/hybrid/gf5/geometry.mjs');
const {generate} = await import('../tools/hybrid/fresh/synth/core.mjs');
const {lib} = await import('../tools/hybrid/gf88/scan.mjs');
const {screen} = await import('../tools/hybrid/gf810/menu.mjs');

function makeBaseProject() {
  return {
    input: {
      level: 3,
      theme: 3,
      rooms: [
        {wall: 0, floor: 1, from: 0, to: 6, use: 'living'},
        {wall: 0, floor: 1, from: 6, to: 10, use: 'bedroom'},
      ],
      fixed: [[
        {kind: 'door', u: 0.8, b: 0, t: 2.1, width: 1.0},
        {kind: 'window', u: 3.0, b: 0.8, t: 2.2, width: 1.2},
        {kind: 'window', u: 8.0, b: 0.8, t: 2.2, width: 1.0},
      ]],
    },
  };
}

test('adjustedProject and checkAdjusted apply +10cm width, shift, sill, and gf824.original', () => {
  const base = makeBaseProject();
  const row = {
    cm: 10,
    adjust: true,
    changes: [[0, 1], [0, 2]],
    shifts: [-5, 10],
    sills: [5, 10],
    extra: 1,
    repair: {walls: [0], spacing: true, boards: false, fold: false},
  };
  const next = adjustedProject(base, row);
  assert.equal(next.input.fixed[0][1].width, 1.3);
  assert.equal(next.input.fixed[0][1].u, 2.95);
  assert.equal(next.input.fixed[0][1].b, 0.85);
  assert.equal(next.input.fixed[0][2].width, 1.1);
  assert.equal(next.input.fixed[0][2].u, 8.1);
  assert.equal(next.input.fixed[0][2].b, 0.9);
  assert.deepEqual(next.input.gf824.original, [[0, 1, 1.2, 3.0], [0, 2, 1.0, 8.0]]);

  const {gf824, ...input} = next.input;
  assert.ok(gf824);
  checkAdjusted(base, {...next, input}, [[0, 1]], row);
});

test('rejects invalid shifts/sills, area loss, room exit, duplicates, and forbidden mutations', () => {
  const base = makeBaseProject();
  const okRow = {cm: 10, adjust: true, changes: [[0, 1]], shifts: [5], sills: [5], extra: 0, repair: null};

  // Invalid shift / sill
  assert.throws(() => adjustedProject(base, {...okRow, shifts: [3]}));
  assert.throws(() => adjustedProject(base, {...okRow, shifts: [15]}));
  assert.throws(() => adjustedProject(base, {...okRow, sills: [-5]}));
  assert.throws(() => adjustedProject(base, {...okRow, sills: [25]}));

  // Duplicate change
  assert.throws(() => adjustedProject(base, {...okRow, changes: [[0, 1], [0, 1]], shifts: [0, 0], sills: [0, 0]}));

  // Area decrease: width=1.2, height=0.8 (b=1.4, t=2.2) -> old area=0.96; +0.1w & +0.2sill -> 1.3*0.6=0.78 < 0.96
  const shortWin = makeBaseProject();
  shortWin.input.fixed[0][1].b = 1.4;
  assert.throws(() => adjustedProject(shortWin, {...okRow, sills: [20]}));

  // Window exits room boundary (u=5.35, width=1.2 -> right=5.95; +10cm & +10cm shift -> right=6.10 > 6.0)
  const edgeWin = makeBaseProject();
  edgeWin.input.fixed[0][1].u = 5.35;
  assert.throws(() => adjustedProject(edgeWin, {...okRow, shifts: [10], sills: [0]}));

  // Forbidden mutation caught by checkAdjusted
  const next = adjustedProject(base, okRow);
  const mutated = structuredClone(next);
  mutated.input.theme = 7;
  assert.throws(() => checkAdjusted(base, mutated, [[0, 1]], okRow));

  // Missing living window caught by checkAdjusted
  assert.throws(() => checkAdjusted(base, next, [[0, 1], [0, 2]], okRow));
});

test('smoke on 651 runs screen-clean adjusted row and legacy cm=10/cm=5 rows through projectFor and measure', () => {
  let picked = null;
  for (const hid of ['h01', 'h02', 'h03', 'h04', 'h05']) {
    const house = loadHouse({id: hid, dir: `outputs/gf830/651/source/houses/${hid}`});
    const item = {id: `651-${hid}`, key: `k-${hid}`, house, project: house.project};
    const before = generate(lib, structuredClone(item.project.input));
    const {fixed, rooms, level} = item.project.input;
    const living = [];
    for (let w = 0; w < fixed.length; w++) {
      for (let i = 0; i < fixed[w].length; i++) {
        const o = fixed[w][i];
        if (o.kind === 'window' && findRoom(rooms, level, w, o).use === 'living') living.push([w, i]);
      }
    }
    for (const [sh, si] of [[5, 5], [-5, 5], [5, 0], [-5, 0], [0, 5]]) {
      const shifts = living.map((_, k) => (k === 0 ? sh : 0));
      const sills = living.map((_, k) => (k === 0 ? si : 0));
      const adjRow = {cm: 10, adjust: true, changes: living, shifts, sills, extra: 0, repair: null, features: {}};
      try {
        const pAdj = projectFor(item.project, adjRow);
        if (screen(before, pAdj).length === 0) {
          picked = {item, living, adjRow, pAdj};
          break;
        }
      } catch { /* try next */ }
    }
    if (picked) break;
  }
  assert.ok(picked, 'Expected a screen-clean adjusted row on 651 h01..h05');

  const {item, living, adjRow, pAdj} = picked;
  const fixed = item.project.input.fixed;
  const [w0, i0] = living[0];
  assert.ok(Math.abs(pAdj.input.fixed[w0][i0].width - fixed[w0][i0].width - 0.1) < 1e-7);
  assert.ok(Math.abs(pAdj.input.fixed[w0][i0].u - fixed[w0][i0].u - adjRow.shifts[0] / 100) < 1e-7);
  assert.ok(Math.abs(pAdj.input.fixed[w0][i0].b - fixed[w0][i0].b - adjRow.sills[0] / 100) < 1e-7);

  // Legacy cm=10 and cm=5 still work through projectFor
  const p10 = projectFor(item.project, {cm: 10, changes: living, shifts: living.map(() => 0), extra: 0, repair: null});
  assert.ok(Math.abs(p10.input.fixed[w0][i0].width - fixed[w0][i0].width - 0.1) < 1e-7);
  const p5 = projectFor(item.project, {cm: 5, changes: living, shifts: living.map(() => 1), extra: 0, repair: null});
  assert.ok(Math.abs(p5.input.fixed[w0][i0].width - fixed[w0][i0].width - 0.05) < 1e-7);

  // Full measure on adjusted row
  const measured = measure(item, {id: item.id, key: item.key, rows: [adjRow]});
  assert.equal(measured.rows.length, 1);
  assert.equal(typeof measured.rows[0].ok, 'boolean');
  assert.ok(Number.isFinite(measured.base.a));
});

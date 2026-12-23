import assert from 'node:assert/strict';
import {isDeepStrictEqual as same} from 'node:util';
import {install} from '../gf821/install.mjs';

install();
const {generate} = await import('../fresh/synth/core.mjs');
const {lib} = await import('../gf88/scan.mjs');
const {raster} = await import('../gf815/eyes.mjs');
const {findRoom} = await import('../gf5/geometry.mjs');

const EPS = 1e-6;
const defaultBuild = project => generate(lib, structuredClone(project.input));

function validateInputs(id, oldProject, bestProject) {
  assert(typeof id === 'string' && id.length > 0, 'Invalid house id');
  for (const [label, proj] of [['oldProject', oldProject], ['bestProject', bestProject]]) {
    assert(proj?.input && Array.isArray(proj.input.fixed), `Invalid ${label}.input.fixed`);
    assert(Array.isArray(proj.input.rooms) && Number.isFinite(proj.input.level), `Invalid ${label}.input.rooms/level`);
  }
}

function frameBox(wall, models) {
  let width = 0;
  let height = 0;
  for (const h of models) {
    const w = h.walls[wall];
    const maxTop = Math.max(...w.top.map(t => t[1]), h.c.level * h.c.floors + h.c.rise);
    width = Math.max(width, 40 + Math.ceil(w.length * 40));
    height = Math.max(height, 40 + Math.ceil(40 * maxTop));
  }
  assert(Number.isFinite(width) && width > 40 && Number.isFinite(height) && height > 40, `Invalid box on wall ${wall + 1}`);
  return [width, height];
}

function renderPng(draw, h, wall, box) {
  const png = draw(h, wall, box);
  assert(typeof png === 'string' && png.length > 0, `Empty PNG on wall ${wall + 1}`);
  return png;
}

function wallChanges(oldInput, oldW, bestW, wall) {
  assert.equal(oldW.openings.length, bestW.openings.length, `Opening count mismatch on wall ${wall + 1}`);
  const changes = [];
  for (let i = 0; i < oldW.openings.length; i++) {
    const o1 = oldW.openings[i];
    const o2 = bestW.openings[i];
    assert.equal(o1.kind, o2.kind, `Opening kind changed at wall ${wall + 1}, opening ${i + 1}`);
    if (Math.abs(o2.width - o1.width) <= EPS) continue;
    assert.equal(o1.kind, 'window', `Non-window width changed at wall ${wall + 1}, opening ${i + 1}`);
    assert(Number.isFinite(o1.width) && Number.isFinite(o2.width), `Non-finite width at wall ${wall + 1}, opening ${i + 1}`);
    const living = findRoom(oldInput.rooms, oldInput.level, wall, o1).use === 'living';
    changes.push({opening: i + 1, living, from: o1.width, to: o2.width});
  }
  return changes;
}

export function render(id, oldProject, bestProject, {build = defaultBuild, draw = raster} = {}) {
  validateInputs(id, oldProject, bestProject);
  const unchanged = same(oldProject, bestProject);
  const oldH = build(oldProject);
  const bestH = unchanged ? oldH : build(bestProject);
  assert.equal(oldH.walls.length, bestH.walls.length, `Wall count mismatch in ${id}`);

  const out = [];
  for (let w = 0; w < oldH.walls.length; w++) {
    const box = frameBox(w, unchanged ? [oldH] : [oldH, bestH]);
    const oldPng = renderPng(draw, oldH, w, box);
    const bestPng = unchanged ? oldPng : renderPng(draw, bestH, w, box);
    const changes = unchanged ? [] : wallChanges(oldProject.input, oldH.walls[w], bestH.walls[w], w);
    if (changes.length > 0) {
      assert.notEqual(oldPng, bestPng, `Width changed on wall ${w + 1} of ${id} without visual diff`);
    }
    out.push({wall: w + 1, old: oldPng, best: bestPng, changes});
  }
  return out;
}

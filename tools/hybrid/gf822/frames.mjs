import assert from 'node:assert/strict';
import {raster} from '../gf815/eyes.mjs';

const ALLOWED_CODES = new Set([0, 45, 47]);

function validateArgs(id, wall, before, first, best, code, fold) {
  assert(typeof id === 'string' && id.length > 0, 'Invalid house id');
  assert(Number.isInteger(wall) && wall >= 0, 'Invalid wall index');
  assert(ALLOWED_CODES.has(code), `Unsupported shutter code: ${code}`);
  assert(typeof fold === 'boolean', 'fold must be boolean');
  for (const h of [before, first, best]) {
    assert(h && Array.isArray(h.walls) && h.walls[wall], `Missing wall ${wall}`);
    assert(h.c && h.decor && Array.isArray(h.decor.parts), 'Invalid house model');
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
  assert(Number.isFinite(width) && width > 40 && Number.isFinite(height) && height > 40, 'Invalid frame box');
  return [width, height];
}

const hasShutter = (h, wall, opening, code) =>
  h.decor.parts.some(p => p.wall === wall && p.opening === opening && p.id === code);

function hideShutters(h, wall, code, openings) {
  const parts = h.decor.parts.filter(p => !(p.wall === wall && p.id === code && openings.has(p.opening)));
  return {...h, decor: {...h.decor, parts}};
}

function collectNewOpenings(wall, before, best, code) {
  const entries = [];
  for (const [opening, o] of best.walls[wall].openings.entries()) {
    if (o.kind !== 'window') continue;
    if (hasShutter(best, wall, opening, code) && !hasShutter(before, wall, opening, code)) {
      entries.push([opening, o]);
    }
  }
  assert(entries.length > 0, `No new shutter parts for code ${code} on wall ${wall}`);
  return entries;
}

function renderPng(render, h, wall, box) {
  const png = render(h, wall, box);
  assert(typeof png === 'string' && png.length > 0, 'Empty rendered frame');
  return png;
}

export function frames(id, wall, before, first, best, code, fold, render = raster) {
  validateArgs(id, wall, before, first, best, code, fold);
  const box = frameBox(wall, [before, first, best]);
  const source = renderPng(render, before, wall, box);
  const firstImg = first === before ? source : renderPng(render, first, wall, box);
  const actual = best === before ? source : best === first ? firstImg : renderPng(render, best, wall, box);
  const images = {source, first: firstImg, actual, ref: actual};
  if (code === 0) return {id, images, samples: []};

  const entries = collectNewOpenings(wall, before, best, code);
  const allNew = new Set(entries.map(([opening]) => opening));
  images.ref = renderPng(render, hideShutters(best, wall, code, allNew), wall, box);
  assert.notEqual(images.actual, images.ref, 'Actual frame does not differ from ref');

  const kind = fold ? 'repair' : 'standard';
  const samples = entries.map(([opening, o]) => {
    const {u, b, t, width} = o;
    assert([u, b, t, width].every(Number.isFinite), `Non-finite opening geometry at ${opening}`);
    const removed = `without-${opening}`;
    images[removed] = entries.length === 1
      ? images.ref
      : renderPng(render, hideShutters(best, wall, code, new Set([opening])), wall, box);
    assert.notEqual(images.actual, images[removed], `Actual frame does not differ from ${removed}`);
    return {
      image: 'actual', removed, pair: `${id}-${wall}-${kind}-${opening}`,
      opening, u, b, t, width, job: 'shutters', kind, yes: true, reference: 'ref', source: 'source',
    };
  });
  return {id, images, samples};
}

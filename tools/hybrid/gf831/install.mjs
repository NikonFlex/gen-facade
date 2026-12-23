import '../gf828/install.mjs';
import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {findRoom, roundMeters} from '../gf5/geometry.mjs';

const EPS = 1e-7;
const ALLOWED_SHIFTS = new Set([-10, -5, 0, 5, 10]);
const ALLOWED_SILLS = new Set([0, 5, 10, 15, 20]);

function replaceOnce(source, from, to) {
  assert.equal(source.split(from).length, 2, `GF8.31 expects anchor: ${from}`);
  return source.replace(from, () => to);
}

function assertValidDelta(base, w, was, next, sh, si) {
  assert(ALLOWED_SHIFTS.has(sh), `Invalid shift cm: ${sh}`);
  assert(ALLOWED_SILLS.has(si), `Invalid sill cm: ${si}`);
  assert(next.t > next.b + 1e-6, 'Window height collapsed');
  const oldArea = was.width * (was.t - was.b);
  const newArea = next.width * (next.t - next.b);
  assert(newArea >= oldArea - EPS, 'Window area decreased');
  const oldRoom = findRoom(base.input.rooms, base.input.level, w, was);
  const newRoom = findRoom(base.input.rooms, base.input.level, w, next);
  assert.deepEqual(newRoom, oldRoom, 'Window moved outside original room');
}

export function adjustedProject(base, row) {
  const {cm, adjust, changes, shifts, sills, repair} = row ?? {};
  assert(adjust === true && cm === 10, 'adjustedProject requires adjust=true and cm=10');
  assert(Array.isArray(changes) && changes.length > 0, 'Non-empty changes required');
  assert(Array.isArray(shifts) && shifts.length === changes.length, 'shifts length mismatch');
  assert(Array.isArray(sills) && sills.length === changes.length, 'sills length mismatch');

  const p = structuredClone(base);
  const seen = new Set();
  const original = [];
  for (let j = 0; j < changes.length; j++) {
    const [w, i] = changes[j];
    const key = `${w}/${i}`;
    assert(!seen.has(key), `Duplicate change ${key}`);
    seen.add(key);
    const was = base.input.fixed[w]?.[i];
    const o = p.input.fixed[w]?.[i];
    assert(was?.kind === 'window' && o?.kind === 'window', `Opening ${key} is not a window`);
    const sh = shifts[j];
    const si = sills[j];
    assert(ALLOWED_SHIFTS.has(sh) && ALLOWED_SILLS.has(si), `Invalid shift/sill at ${key}`);
    original.push([w, i, o.width, o.u]);
    o.width = roundMeters(o.width + 0.1);
    o.u = roundMeters(o.u + sh / 100);
    o.b = roundMeters(o.b + si / 100);
    assertValidDelta(base, w, was, o, sh, si);
  }
  if (repair) p.input.gf824 = {...repair, original};
  return p;
}

export function checkAdjusted(base, project, living, row) {
  const {cm, adjust, changes, shifts, sills, extra} = row ?? {};
  assert(adjust === true && cm === 10, 'checkAdjusted requires adjust=true and cm=10');
  assert(Array.isArray(changes) && changes.length > 0, 'Non-empty changes required');
  assert(Array.isArray(shifts) && shifts.length === changes.length, 'shifts length mismatch');
  assert(Array.isArray(sills) && sills.length === changes.length, 'sills length mismatch');

  const seen = new Set(changes.map(pair => pair.join('/')));
  assert(seen.size === changes.length && living.length > 0 && living.every(pair => seen.has(pair.join('/'))), 'Missing living window or duplicate');
  assert.equal(extra, changes.length - living.length, 'extra count mismatch');

  const restored = structuredClone(project);
  for (let j = 0; j < changes.length; j++) {
    const [w, i] = changes[j];
    const was = base.input.fixed[w][i];
    const o = restored.input.fixed[w][i];
    const sh = shifts[j];
    const si = sills[j];
    assert(o.kind === 'window', `Opening ${w}/${i} is not a window`);
    assert(Math.abs(o.width - was.width - 0.1) < EPS, `Width delta mismatch at ${w}/${i}`);
    assert(Math.abs(o.u - was.u - sh / 100) < EPS, `Shift delta mismatch at ${w}/${i}`);
    assert(Math.abs(o.b - was.b - si / 100) < EPS, `Sill delta mismatch at ${w}/${i}`);
    assertValidDelta(base, w, was, o, sh, si);
    o.width = was.width;
    o.u = was.u;
    o.b = was.b;
  }
  assert.deepEqual(restored, base, 'Protected project fields mutated');
}

function patchRun(source) {
  const head = "import {adjustedProject,checkAdjusted} from '../gf831/install.mjs';\n";
  let v = replaceOnce(
    source,
    'export function projectFor(before,row){if(row.cm===5)return halfProject(before,row);const {changes,repair}=row;',
    'export function projectFor(before,row){if(row.adjust===true)return adjustedProject(before,row);if(row.cm===5)return halfProject(before,row);const {changes,repair}=row;',
  );
  v = replaceOnce(
    v,
    '(row.cm===5?checkHalf:checkChanges)(ctx.project,{...p,input},living,row);',
    '(row.adjust===true?checkAdjusted:row.cm===5?checkHalf:checkChanges)(ctx.project,{...p,input},living,row);',
  );
  return head + v;
}

const targetUrl = new URL('../gf825/run.mjs', import.meta.url).href;
registerHooks({
  load(url, ctx, next) {
    const mod = next(url, ctx);
    if (url !== targetUrl) return mod;
    return {...mod, source: patchRun(Buffer.from(mod.source).toString())};
  },
});

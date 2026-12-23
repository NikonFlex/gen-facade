import assert from 'node:assert/strict';
import {isDeepStrictEqual as same} from 'node:util';
import {check31} from '../fresh/synth/check31.mjs';
import {generate, roofAt} from '../fresh/synth/core.mjs';
import {outlets} from '../fresh/synth/outlets31.mjs';
import {findRoom, roundMeters} from '../gf5/geometry.mjs';
import {isRefusalError} from '../gf6/engine.mjs';
import {createContext, evaluate} from '../gf8/engine.mjs';
import {inspectDrain} from '../gf8/linked/drain.mjs';
import {score} from '../gf82/choice.mjs';
import {diagnostics} from '../gf85/quality.mjs';
import {lib} from '../gf88/scan.mjs';
import {screen} from '../gf810/menu.mjs';
import {decorFlags} from '../gf811/decor.mjs';
import {linked, otherRooms} from '../gf811/menu.mjs';
import {grade} from '../gf819/scan.mjs';
import {facts, verifyZones} from '../gf819/surface.mjs';

const STEPS_CM = new Set([0, 10, 20, 30]);
const SCOPES = new Set([0, 1]);
const THEMES = new Set([-1, 3, 4, 7, 33, 17, 20]);
const MATERIALS = new Set(['keep', 'brick', 'plaster', 'wood']);
const CONTRAST_THRESHOLD = 0.10;
const EPS = 1e-6;

const fail = reason => ({ok: false, reason});

function validateAction(action) {
 if (!action || typeof action !== 'object') {
  throw new TypeError('action должен быть объектом');
 }
 const {dw, up, scope, theme, material} = action;
 if (!STEPS_CM.has(dw)) throw new TypeError(`Недопустимый dw: ${String(dw)}`);
 if (!STEPS_CM.has(up)) throw new TypeError(`Недопустимый up: ${String(up)}`);
 if (!SCOPES.has(scope)) throw new TypeError(`Недопустимый scope: ${String(scope)}`);
 if (dw === 0 && up === 0 && scope !== 0) {
  throw new TypeError('При dw=0 и up=0 требуется scope=0');
 }
 if (!THEMES.has(theme)) throw new TypeError(`Недопустимый theme: ${String(theme)}`);
 if (!MATERIALS.has(material)) throw new TypeError(`Недопустимый material: ${String(material)}`);
 return {dw, up, scope, theme, material};
}

function applyLivingWindows(base, project, dw, up) {
 const {fixed, rooms, level} = base.input;
 fixed.forEach((xs, i) => xs.forEach((o, j) => {
  if (o.kind !== 'window') return;
  if (findRoom(rooms, level, i, o).use !== 'living') return;
  const v = project.input.fixed[i][j];
  if (dw > 0) v.width = roundMeters(o.width + dw / 100);
  if (up > 0) v.t = roundMeters(o.t + up / 100);
 }));
}

function familiesFor(action) {
 const families = [];
 if (action.dw > 0 || action.up > 0) families.push('window');
 if (action.theme >= 0) families.push('theme');
 if (action.material !== 'keep') families.push('material');
 return families;
}

function countChangedWindows(base, next) {
 let count = 0;
 base.input.fixed.forEach((xs, i) => xs.forEach((o, j) => {
  if (o.kind !== 'window') return;
  const v = next.input.fixed[i][j];
  if (o.width !== v.width || o.t !== v.t || o.b !== v.b || o.u !== v.u) count++;
 }));
 return count;
}

export function windowsMaterialized(fixed, h) {
 if (!Array.isArray(fixed) || fixed.length !== h.walls.length) return false;
 return fixed.every((reqWall, w) => {
  const reqWins = reqWall.filter(o => o.kind === 'window');
  const matWins = h.walls[w].openings.filter(o => o.kind === 'window');
  if (reqWins.length !== matWins.length) return false;
  return reqWins.every((a, i) => {
   const b = matWins[i];
   return (
    Math.abs(a.u - b.u) <= EPS &&
    Math.abs(a.width - b.width) <= EPS &&
    Math.abs(a.b - b.b) <= EPS &&
    Math.abs(a.t - b.t) <= EPS
   );
  });
 });
}

function entryContrastOk(h) {
 if (h.c.finish !== 'entry') return true;
 const zones = h.metrics?.finishes?.zones ?? [];
 const zone = zones.find(z =>
  z.role === 'accent' &&
  h.walls[z.wall].openings.some(o => o.kind === 'entry' && o.u >= z.from && o.u <= z.to),
 );
 if (!zone) return true;
 return zone.main?.delta !== null && Number(zone.main?.delta) >= CONTRAST_THRESHOLD - EPS;
}

function beltPreserved(before, h, fixedChanged) {
 if (before.c.finish !== 'base') return true;
 if (!fixedChanged) {
  verifyZones(before, h, {reduce: false});
  return true;
 }
 const old = before.metrics?.finishes?.zones ?? [];
 const zones = h.metrics?.finishes?.zones ?? [];
 if (h.c.finish !== before.c.finish || h.c.secondary !== before.c.secondary) return false;
 if (zones.length !== old.length) return false;
 return old.every((exp, i) => {
  const z = zones[i];
  return (
   z.wall === exp.wall &&
   z.role === exp.role &&
   z.material === exp.material &&
   Math.abs(z.from - exp.from) <= EPS &&
   Math.abs(z.to - exp.to) <= EPS &&
   Math.abs(z.bottom - exp.bottom) <= EPS &&
   Math.abs(z.top - exp.top) <= EPS
  );
 });
}

export function qualityFor(before, h, signals, baseSignals, fixedChanged = false) {
 const drain = inspectDrain(h, {outletsFn: outlets, roofAtFn: roofAt});
 const belt = beltPreserved(before, h, fixedChanged);
 const row = {
  signals,
  facts: {japanese: false, covered: drain.covered, belt, contrast: entryContrastOk(h)},
 };
 const q = diagnostics(score('garden', row, baseSignals).rules, h);
 return {a: q.a, flags: q.rules.map(r => r.pass)};
}

function formatDecorIssue(issue) {
 const where = issue.opening == null ? `w${issue.wall}` : `w${issue.wall}o${issue.opening}`;
 return `decor:${issue.kind}:${issue.id}@${where}`;
}

function buildSuccess(state, project, h, evalRes) {
 const {ctx, before} = state;
 const fixedChanged = !same(project.input.fixed, ctx.project.input.fixed);
 const q = qualityFor(before, h, evalRes.signals, ctx.base.signals, fixedChanged);
 const f = facts(h);
 return {
  ok: true,
  hash: evalRes.hash,
  lux: evalRes.signals.living,
  a: q.a,
  flags: q.flags,
  privateRays: evalRes.signals.privateRays,
  outside: otherRooms(ctx.project, project),
  main: f.main,
  trim: f.trim,
  material: f.material,
  theme: h.c.theme,
  mainShare: f.mainShare,
  contrast: f.contrast,
  windows: countChangedWindows(ctx.project, project),
 };
}

export function projectFor(state, action) {
 const act = validateAction(action);
 const base = state.ctx.project;
 let next = structuredClone(base);
 if (act.dw > 0 || act.up > 0) {
  applyLivingWindows(base, next, act.dw, act.up);
  if (act.scope === 1) next = linked(base, next, act.dw > 0);
 }
 if (act.theme >= 0) {
  next.input.theme = act.theme;
  next.input.colors = {};
 }
 if (act.material !== 'keep') {
  next.input.material = act.material;
 }
 return next;
}

export function setup(house) {
 const ctx = createContext(lib, house);
 const before = generate(lib, structuredClone(ctx.project.input));
 const evalRes = {hash: ctx.base.hash, signals: ctx.base.signals};
 const base = buildSuccess({ctx, before}, ctx.project, before, evalRes);
 assert.ok(base.ok && base.hash === ctx.base.hash && base.lux > 0);
 assert.equal(base.flags.length, 12);
 return {ctx, before, base};
}

export function checkCandidate(state, project, act) {
 const {ctx, before, base} = state;
 const fixedChanged = !same(project.input.fixed, ctx.project.input.fixed);
 if (fixedChanged) {
  const issues = screen(before, project);
  if (issues.length) return fail(issues.map(x => x.rule).join('; '));
 }
 const evalRes = evaluate(ctx, project, familiesFor(act));
 if (!evalRes.ok) return fail(evalRes.reason);
 const after = generate(lib, structuredClone(project.input));
 if (fixedChanged) check31(after);
 else check31(after, before);
 if (fixedChanged && !windowsMaterialized(project.input.fixed, after)) {
  return fail('windows-not-materialized');
 }
 const decor = decorFlags(before, after);
 if (decor.length) return fail(decor.map(formatDecorIssue).join('; '));
 const res = buildSuccess(state, project, after, evalRes);
 const reason = grade(base.flags, res.flags);
 if (reason) return fail(reason);
 return res;
}

export function trial(state, action) {
 const act = validateAction(action);
 try {
  const project = projectFor(state, act);
  return checkCandidate(state, project, act);
 } catch (error) {
  if (!isRefusalError(error)) throw error;
  return fail(error.message);
 }
}

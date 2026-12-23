import {isDeepStrictEqual as same} from 'node:util';
import {diagnose} from '../fresh/arch34/facadeStudy.mjs';
import {measureFacade} from '../fresh/arch35/facade.mjs';
import {record} from '../fresh/arch35/joint.mjs';
import {checkPlan} from '../fresh/arch35/plan.mjs';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {inspect as corpusInspect} from '../fresh/corpus33/candidate.mjs';
import {owners} from '../fresh/corpus36/grid.mjs';
import {check31} from '../fresh/synth/check31.mjs';
import {generate} from '../fresh/synth/core.mjs';
import {profiles21} from '../fresh/synth/styles21.mjs';
import {assertFiniteNumbers, findRoom, livingMinLux} from '../gf5/geometry.mjs';
import {guardGf6, isRefusalError} from '../gf6/engine.mjs';
import {computeMaterialized} from '../gf8/engine.mjs';
import {screen} from '../gf810/menu.mjs';
import {decorFlags} from '../gf811/decor.mjs';
import {grade} from '../gf819/scan.mjs';
import {facts} from '../gf819/surface.mjs';
import {qualityFor, windowsMaterialized} from '../gf9/engine.mjs';

const ALLOWED_INPUT = new Set(['fixed', 'theme', 'material', 'colors']);
const EPS = 1e-6;
const fail = reason => ({ok: false, reason});
const isWin = o => o.kind === 'window';
const doorsOf = fixed => fixed.map(row => row.filter(o => !isWin(o)));
const countWindows = fixed => fixed.reduce((s, row) => s + row.filter(isWin).length, 0);

function checkFrozenFields(baseProject, project) {
 for (const key of new Set([...Object.keys(baseProject), ...Object.keys(project)])) {
  if (key === 'input') continue;
  if (!same(baseProject[key], project[key])) throw Error(`Изменено запрещённое поле ${key}`);
 }
 const bi = baseProject.input;
 const ni = project.input;
 for (const key of new Set([...Object.keys(bi), ...Object.keys(ni)])) {
  if (ALLOWED_INPUT.has(key)) continue;
  if (!same(bi[key], ni[key])) throw Error(`Изменено запрещённое поле input.${key}`);
 }
}

function windowSig(wall, level, o) {
 const floor = 1 + Math.floor((o.b + EPS) / level);
 const r = x => Math.round(x * 1e6);
 return `${wall}|${floor}|${r(o.u)}|${r(o.width)}|${r(o.b)}|${r(o.t)}|${o.panes ?? ''}`;
}

function roomWindowMap(rooms, level, fixed) {
 const map = new Map();
 fixed.forEach((xs, w) => xs.forEach(o => {
  if (!isWin(o)) return;
  const room = findRoom(rooms, level, w, o);
  if (room.use === 'living') return;
  const list = map.get(room.id) ?? [];
  list.push(windowSig(w, level, o));
  map.set(room.id, list);
 }));
 for (const list of map.values()) list.sort();
 return map;
}

export function changedOutsideRooms(rooms, level, baseFixed, nextFixed) {
 const before = roomWindowMap(rooms, level, baseFixed);
 const after = roomWindowMap(rooms, level, nextFixed);
 const ids = new Set([...before.keys(), ...after.keys()]);
 return [...ids].filter(id => !same(before.get(id) ?? [], after.get(id) ?? [])).sort();
}

function checkCompositionQuality(baseQ, nextQ) {
 const errors = [];
 for (const [key, label] of [['rhythm', 'ритм'], ['aligned', 'выравнивание']]) {
  const [bOk, bN] = baseQ[key];
  const [nOk, nN] = nextQ[key];
  if (bN > 0 && (nN === 0 || nOk / nN < bOk / bN - EPS)) errors.push(label);
 }
 if (baseQ.mirror !== null && (nextQ.mirror === null || nextQ.mirror < baseQ.mirror - EPS)) {
  errors.push('симметрия входа');
 }
 return errors;
}

function buildSignals(observed, rec, plan, mat) {
 const signals = {
  living: livingMinLux(rec.lux, plan),
  privateRays: rec.privateRays,
  light: rec.light,
  garden: observed.garden?.style ?? null,
  appliedCount: rec.applied.length,
  applied: [...rec.applied],
  svgHash: mat.svgHash,
  gardenHash: mat.gardenHash,
  outlets: rec.outlets,
  checks: rec.checks,
 };
 assertFiniteNumbers(signals);
 return signals;
}

function formatDecorIssue(issue) {
 const where = issue.opening == null ? `w${issue.wall}` : `w${issue.wall}o${issue.opening}`;
 return `decor:${issue.kind}:${issue.id}@${where}`;
}

function checkProjectInput(ctx, project) {
 checkFrozenFields(ctx.project, project);
 if (!same(doorsOf(ctx.project.input.fixed), doorsOf(project.input.fixed))) {
  return {reason: 'Изменены двери'};
 }
 checkGrid(project.input.fixed);
 return {fixedChanged: !same(project.input.fixed, ctx.project.input.fixed), reason: ''};
}

function checkGeometryBasics(house, project, h) {
 checkPlan(house.plan, h);
 const roomOwners = owners(h, house.plan.zones);
 if (!windowsMaterialized(project.input.fixed, h)) return {reason: 'windows-not-materialized'};
 if (h.decor.parts.some(r => r.cut)) return {reason: 'Несогласованный вырез'};
 return {roomOwners, reason: ''};
}

function checkQualityAndShutters(before, baseQuality, h, quality) {
 const compErrors = checkCompositionQuality(baseQuality, quality);
 if (compErrors.length) return {reason: compErrors.join('; ')};
 const decor = decorFlags(before, h);
 const shutters = decor.filter(d => d.kind === 'shutter');
 if (shutters.length) return {reason: shutters.map(formatDecorIssue).join('; ')};
 return {decor, reason: ''};
}

function strictReasonsFor(state, project, info) {
 const {ctx, before} = state;
 const reasons = [];
 if (info.fixedChanged) {
  const issues = screen(before, project);
  if (issues.length) reasons.push(...issues.map(x => x.rule));
 }
 if (!same(info.roomOwners, ctx.baseCtx.roomOwners)) reasons.push('владельцы');
 if (info.rawReasons.includes('знаменатели')) reasons.push('знаменатели');
 const changedDecor = info.decor.filter(d => d.kind === 'added' || d.kind === 'lost');
 if (changedDecor.length) reasons.push(...changedDecor.map(formatDecorIssue));
 return reasons;
}

function successResult(state, project, h, info) {
 const {ctx} = state;
 const {signals, q, rawReasons, decor, roomOwners, fixedChanged, hash} = info;
 const strictReasons = strictReasonsFor(state, project, {
  fixedChanged, roomOwners, rawReasons, decor,
 });
 const f = facts(h);
 const {rooms, level, fixed} = ctx.project.input;
 return {
  ok: true, hash, lux: signals.living, a: q.a, flags: q.flags,
  privateRays: signals.privateRays,
  outside: changedOutsideRooms(rooms, level, fixed, project.input.fixed),
  main: f.main, trim: f.trim, material: f.material, theme: h.c.theme,
  mainShare: f.mainShare, contrast: f.contrast,
  windows: countWindows(project.input.fixed),
  strict: strictReasons.length === 0,
  strictReason: strictReasons.join('; '),
 };
}

function evaluateProject(state, project) {
 const {ctx, before, base} = state;
 const {house} = ctx;
 const inputCheck = checkProjectInput(ctx, project);
 if (inputCheck.reason) return fail(inputCheck.reason);
 const {row, observed} = corpusInspect(ctx.lib, project, house.card.style, house.card.id);
 if (row.signature !== house.card.signature) return fail('Изменён объём дома');
 const h = observed.geometry;
 const geom = checkGeometryBasics(house, project, h);
 if (geom.reason) return fail(geom.reason);
 check31(h);
 const study = diagnose(h, house.plan, ctx.evalCache);
 const quality = measureFacade(h);
 const codes = profiles21[house.card.style - 1].items.filter(id => study.applied.includes(id));
 const rec = record('gf10', study, quality, codes);
 const rawReasons = guardGf6(ctx.baseCtx.rec, rec);
 const hardReasons = rawReasons.filter(r => r !== 'знаменатели');
 if (hardReasons.length) return fail(hardReasons.join('; '));
 const qs = checkQualityAndShutters(before, ctx.baseCtx.rec.quality, h, quality);
 if (qs.reason) return fail(qs.reason);
 const mat = computeMaterialized(observed);
 const signals = buildSignals(observed, rec, house.plan, mat);
 const q = qualityFor(before, h, signals, ctx.base.signals, inputCheck.fixedChanged);
 const recReason = grade(base.flags, q.flags);
 if (recReason) return fail(recReason);
 return successResult(state, project, h, {
  signals, q, rawReasons, decor: qs.decor,
  roomOwners: geom.roomOwners, fixedChanged: inputCheck.fixedChanged, hash: mat.hash,
 });
}

function checkEarlyProject(state, project) {
 const {ctx, before, base} = state;
 const inputCheck = checkProjectInput(ctx, project);
 if (inputCheck.reason) return inputCheck.reason;
 const h = generate(ctx.lib, structuredClone(project.input));
 const geom = checkGeometryBasics(ctx.house, project, h);
 if (geom.reason) return geom.reason;
 const quality = measureFacade(h);
 const pairs = [quality.corner, quality.pier, quality.aspect];
 const checks = pairs.map(([ok, n]) => n - ok);
 if (ctx.baseCtx.rec.checks.some((n, i) => !Number.isInteger(checks[i]) || checks[i] > n)) {
  return 'геометрия';
 }
 const qs = checkQualityAndShutters(before, ctx.baseCtx.rec.quality, h, quality);
 if (qs.reason) return qs.reason;
 const signals = {...ctx.base.signals, checks};
 const q = qualityFor(before, h, signals, ctx.base.signals, inputCheck.fixedChanged);
 return grade(base.flags, q.flags);
}

export function early(state, project) {
 if (!project || typeof project !== 'object' || !Array.isArray(project.input?.fixed)) {
  throw new TypeError('Проект должен содержать непустой input.fixed');
 }
 try {
  return checkEarlyProject(state, project);
 } catch (error) {
  if (!isRefusalError(error)) throw error;
  return error.message;
 }
}

export function judge(state, project) {
 if (!project || typeof project !== 'object' || !Array.isArray(project.input?.fixed)) {
  throw new TypeError('Проект должен содержать непустой input.fixed');
 }
 try {
  return evaluateProject(state, project);
 } catch (error) {
  if (!isRefusalError(error)) throw error;
  return fail(error.message);
 }
}

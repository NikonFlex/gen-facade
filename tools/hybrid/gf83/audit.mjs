import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {rank} from './run.mjs';

const ALLOWED_TRIM_LOSS = new Set([110, 112]);
const ALLOWED_PAINTS = new Set([8, 9]);
const EPS = 1e-6;

const readJson = file => JSON.parse(readFileSync(file, 'utf8'));

function verifyEntryAccentIsolated(beforeH, afterH) {
 if (beforeH.colors.accent === afterH.colors.accent) return false;
 if (!same({...beforeH.colors, accent: afterH.colors.accent}, afterH.colors)) return false;
 const entries = beforeH.walls.flatMap((w, wall) =>
  w.openings.filter(o => o.kind === 'entry').map(o => ({wall, u: o.u, width: o.width, b: o.b, t: o.t})),
 );
 if (!entries.length) return false;
 const a = beforeH.metrics.finishes.zones;
 const b = afterH.metrics.finishes.zones;
 if (a.length !== b.length) return false;
 const changed = [];
 for (let i = 0; i < a.length; i++) {
  if (a[i].color !== b[i].color || a[i].material !== b[i].material) changed.push(a[i]);
 }
 if (changed.length !== 1) return false;
 const z = changed[0];
 if (z.role !== 'accent' || z.material !== 'wood' || !(Number(z.exposed) > 0)) return false;
 return entries.some(
  e =>
   z.wall === e.wall &&
   z.from <= e.u - e.width / 2 + EPS &&
   z.to >= e.u + e.width / 2 - EPS &&
   z.bottom <= e.b + EPS &&
   z.top >= e.t - EPS,
 );
}

function verifyExceptionInvariants(id, ctx, project, exception, deps) {
 const h = deps.generate(ctx.lib, structuredClone(project.input));
 const applied = deps.check31(h).applied;
 const baseApplied = ctx.baseCtx.rec.applied ?? [];
 const lost = baseApplied.filter(code => !applied.includes(code));

 if (lost.includes(128)) throw new Error(`${id}: потерян код 128`);
 const required = new Set(ctx.project.input.decor?.required ?? []);
 if (lost.some(code => required.has(code))) throw new Error(`${id}: потерян required код`);
 const profileCodes = new Set(ctx.baseCtx.rec.codes ?? []);
 if (lost.some(code => profileCodes.has(code))) throw new Error(`${id}: потерян код профиля`);

 if (exception === 'trim' || exception === 'both') {
  if (lost.some(code => !ALLOWED_TRIM_LOSS.has(code))) {
   throw new Error(`${id}: потеряны недопустимые коды [${lost.join(', ')}]`);
  }
 } else if (lost.length > 0) {
  throw new Error(`${id}: неожиданные потери кодов [${lost.join(', ')}]`);
 }

 const drain = deps.inspectDrain(h, {outletsFn: deps.outlets, roofAtFn: deps.roofAt});
 if (!drain.covered) throw new Error(`${id}: нижняя кромка не покрыта`);
 if (exception === 'flow' || exception === 'both') {
  const fl = deps.flow(h);
  if (!fl.ok) throw new Error(`${id}: проверка flow не пройдена: ${fl.reason}`);
 }
}

function verifyPaintedProject(id, ctx, doc, trial, deps) {
 assert.ok(ALLOWED_PAINTS.has(trial.paint), `${id}: недопустимый paint ${trial.paint}`);
 const trimTrial = doc.trials[doc.picks.trim];
 const trimParent = deps.applyPatch(ctx.project, trimTrial.patch);
 const project = deps.applyPatch(ctx.project, trial.patch);
 const expectedAccent = ctx.lib.themes[trial.paint]?.colors?.accent;
 assert.ok(typeof expectedAccent === 'string' && expectedAccent.length > 0, `${id}: нет accent для темы ${trial.paint}`);

 const expectedColors = {...trimParent.input.colors, accent: expectedAccent};
 assert.deepEqual(project.input.colors, expectedColors, `${id}: изменены не только colors.accent`);
 const withoutColorsA = structuredClone(project);
 const withoutColorsB = structuredClone(trimParent);
 delete withoutColorsA.input.colors;
 delete withoutColorsB.input.colors;
 assert.deepEqual(withoutColorsA, withoutColorsB, `${id}: paint изменил поля помимо colors.accent`);

 const beforeH = deps.generate(ctx.lib, structuredClone(trimParent.input));
 const afterH = deps.generate(ctx.lib, structuredClone(project.input));
 assert.deepEqual(
  afterH.decor?.parts ?? [],
  beforeH.decor?.parts ?? [],
  `${id}: смена цвета акцента задела decor.parts`,
 );
 assert.ok(verifyEntryAccentIsolated(beforeH, afterH), `${id}: перекраска задела лишние зоны`);

 const refProj = structuredClone(ctx.project);
 refProj.input.colors = project.input.colors;
 return {project, checkCtx: {...ctx, project: refProj}};
}

export function auditHouseDoc(ctx, doc, prior, deps) {
 const id = doc.id;
 const origRec = structuredClone(ctx.baseCtx.rec);
 assert.deepEqual(doc.project, ctx.project, `${id}: несовпадение project с базой`);
 assert.deepEqual(prior.project, ctx.project, `${id}: несовпадение project с gf82`);

 const expectedPicks = rank(doc.trials);
 assert.deepEqual(doc.picks, expectedPicks, `${id}: неоптимальный picks`);

 const oldJob = (prior.jobs ?? []).find(j => j.id === 'roof');
 assert.ok(oldJob, `${id}: нет roof задания в gf82`);
 const oldHash = oldJob.trials[oldJob.picks.customer].hash;
 assert.equal(doc.trials[doc.picks.strict].hash, oldHash, `${id}: strict не совпадает с gf82`);

 const unique = [...new Set([doc.picks.strict, doc.picks.flow, doc.picks.trim, doc.picks.color])];
 for (const idx of unique) {
  const trial = doc.trials[idx];
  assert.ok(trial && trial.ok === true, `${id}[${idx}]: победитель не ok`);

  const prepared = trial.paint
   ? verifyPaintedProject(id, ctx, doc, trial, deps)
   : {project: deps.applyPatch(ctx.project, trial.patch), checkCtx: ctx};
  const recomputedPatch = deps.computePatch(ctx.project, prepared.project);
  assert.deepEqual(deps.applyPatch(ctx.project, recomputedPatch), prepared.project, `${id}[${idx}]: patch mismatch`);

  const raw = deps.check(prepared.checkCtx, prepared.project);
  assert.equal(raw.ok, true, `${id}[${idx}]: повтор check не прошёл: ${raw.reason}`);
  assert.equal(raw.hash, trial.hash, `${id}[${idx}]: hash mismatch`);
  assert.deepEqual(raw.facts, trial.facts, `${id}[${idx}]: facts mismatch`);
  assert.deepEqual(raw.signals, trial.signals, `${id}[${idx}]: signals mismatch`);
  assert.equal(raw.exception, trial.exception, `${id}[${idx}]: exception mismatch`);

  const metrics = deps.score('roof', raw, ctx.base.signals);
  assert.equal(metrics.s, trial.s, `${id}[${idx}]: S mismatch`);
  assert.equal(metrics.a, trial.a, `${id}[${idx}]: A mismatch`);

  if (trial.exception !== 'none') {
   verifyExceptionInvariants(id, ctx, prepared.project, trial.exception, deps);
  }
 }

 assert.deepEqual(ctx.baseCtx.rec, origRec, `${id}: мутирован исходный ctx.baseCtx.rec`);
 return {id, selected: 4, replayed: unique.length, ok: true};
}

async function runCli() {
 const ids = process.argv.slice(2).filter(a => !a.startsWith('--'));
 if (!ids.length) {
  throw new TypeError('Usage: node tools/hybrid/gf83/audit.mjs 471-h01 [471-h02 ...]');
 }
 const {load} = await import('../fresh/world33/cases.mjs');
 const {check31} = await import('../fresh/synth/check31.mjs');
 const {generate, roofAt} = await import('../fresh/synth/core.mjs');
 const {outlets} = await import('../fresh/synth/outlets31.mjs');
 const {DEFAULT_SITE} = await import('../gf5/measure.mjs');
 const {applyPatch, computePatch} = await import('../gf8/gallery/patch.mjs');
 const {inspectDrain} = await import('../gf8/linked/drain.mjs');
 const {score} = await import('../gf82/choice.mjs');
 const {context} = await import('../gf82/run.mjs');
 const {check} = await import('./check.mjs');
 const {flow} = await import('./flow.mjs');

 const {lib} = load(DEFAULT_SITE);
 const rowsDir = process.env.GF83_ROWS || 'outputs/gf83/rows';
 const deps = {generate, check31, inspectDrain, flow, outlets, roofAt, score, check, applyPatch, computePatch};
 for (const id of ids) {
  const ctx = context(lib, id);
  const doc = readJson(resolve(rowsDir, `${id}.json`));
  const prior = readJson(resolve('outputs/gf82/rows', `${id}.json`));
  const out = auditHouseDoc(ctx, doc, prior, deps);
  process.stdout.write(`${JSON.stringify(out)}\n`);
 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

import assert from 'node:assert/strict';
import {existsSync, mkdirSync, readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {rank} from './run.mjs';

const DEFAULT_IN_DIR = 'outputs/gf83/rows';
const DEFAULT_OUT_DIR = 'outputs/gf83/local';
const EPS = 1e-6;

const readJson = file => JSON.parse(readFileSync(file, 'utf8'));

export function changedDecorCodes(beforeParts, afterParts) {
 const a = Array.isArray(beforeParts) ? beforeParts : [];
 const b = Array.isArray(afterParts) ? afterParts : [];
 const codes = new Set();
 const maxLen = Math.max(a.length, b.length);
 for (let i = 0; i < maxLen; i++) {
  if (!same(a[i], b[i])) {
   if (a[i]?.id !== undefined) codes.add(a[i].id);
   if (b[i]?.id !== undefined) codes.add(b[i].id);
  }
 }
 return [...codes].sort((x, y) => (Number.isFinite(x) && Number.isFinite(y) ? x - y : String(x).localeCompare(String(y))));
}

function isEntryZoneIsolated(beforeH, afterH) {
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

function rejectedPaintTrial(trial, note) {
 return {
  label: trial.label,
  paint: trial.paint,
  fields: structuredClone(trial.fields),
  ok: false,
  reason: 'shared-accent',
  exception: 'none',
  strictReason: '',
  evidence: {flow: null, lost: [], note},
  issues: [note],
  hash: '',
  s: null,
  a: null,
  facts: null,
  signals: null,
  patch: null,
  rules: [],
  parts: [],
 };
}

export function localizeHouseDoc(ctx, doc, deps) {
 const trimTrial = doc.trials[doc.picks.trim];
 assert.ok(trimTrial && trimTrial.ok && trimTrial.patch, `${doc.id}: нет допустимого trim-родителя`);
 const trimParent = deps.applyPatch(ctx.project, trimTrial.patch);
 const trials = doc.trials.map(trial => {
  if (!trial.paint || trial.ok !== true) return structuredClone(trial);
  const painted = deps.applyPatch(ctx.project, trial.patch);
  const beforeH = deps.generate(ctx.lib, structuredClone(trimParent.input));
  const afterH = deps.generate(ctx.lib, structuredClone(painted.input));
  const beforeParts = beforeH.decor?.parts ?? [];
  const afterParts = afterH.decor?.parts ?? [];
  if (!same(beforeParts, afterParts)) {
   const codes = changedDecorCodes(beforeParts, afterParts);
   const list = codes.length ? codes.join(', ') : 'без кода';
   const note = `Цвет акцента затронул детали декора (коды: ${list}). Остальной фасад менять нельзя.`;
   return rejectedPaintTrial(trial, note);
  }
  if (!isEntryZoneIsolated(beforeH, afterH)) {
   const note = 'Цвет входа общий с другими зонами или не охватывает входную дверь. Остальной фасад менять нельзя.';
   return rejectedPaintTrial(trial, note);
  }
  return structuredClone(trial);
 });
 const rejected = trials.filter((t, i) => t.ok !== doc.trials[i].ok).length;
 const picks = rank(trials);
 return {doc: {...doc, trials, picks}, rejected};
}

async function runCli() {
 const ids = process.argv.slice(2).filter(a => !a.startsWith('--'));
 if (!ids.length) {
  throw new TypeError('Usage: node tools/hybrid/gf83/local.mjs 471-h01 [471-h02 ...]');
 }
 const {load} = await import('../fresh/world33/cases.mjs');
 const {generate} = await import('../fresh/synth/core.mjs');
 const {DEFAULT_SITE} = await import('../gf5/measure.mjs');
 const {applyPatch} = await import('../gf8/gallery/patch.mjs');
 const {context, save} = await import('../gf82/run.mjs');

 const {lib} = load(DEFAULT_SITE);
 const inDir = resolve(process.cwd(), DEFAULT_IN_DIR);
 const outDir = resolve(process.cwd(), DEFAULT_OUT_DIR);
 mkdirSync(outDir, {recursive: true});

 for (const id of ids) {
  const outPath = resolve(outDir, `${id}.json`);
  assert.ok(!existsSync(outPath), `${outPath} уже существует`);
  const ctx = context(lib, id);
  const doc = readJson(resolve(inDir, `${id}.json`));
  const {doc: nextDoc, rejected} = localizeHouseDoc(ctx, doc, {generate, applyPatch});
  save(outPath, nextDoc);
  process.stdout.write(`${id}: rejected=${rejected} color=${nextDoc.picks.color}\n`);
 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

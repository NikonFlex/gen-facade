import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {isRefusalError} from '../../gf6/engine.mjs';
import {inspectDrain} from './drain.mjs';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_LINKED_ROWS_DIR = 'outputs/gf8-linked/rows';
const DEFAULT_OUT_DIR = 'outputs/gf8-linked/bundle';
const PITCHED_ROOFS = ['shed', 'hip', 'gable'];
const EPS = 1e-6;

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

function diffFields(baseProject, nextProject) {
 const changed = [];
 for (const section of ['input', 'yard']) {
  const b = baseProject?.[section] ?? {};
  const n = nextProject?.[section] ?? {};
  for (const k of new Set([...Object.keys(b), ...Object.keys(n)])) {
   if (!same(b[k], n[k])) changed.push(`${section}.${k}`);
  }
 }
 return changed.sort();
}

function verifySingleWoodEntry(h) {
 const entries = h.walls.flatMap((w, wall) =>
  w.openings
   .filter(o => o.kind === 'entry')
   .map(o => ({wall, u: o.u, width: o.width, b: o.b, t: o.t})),
 );
 if (entries.length !== 1) return {met: false, accentMainDelta: null};
 const door = entries[0];
 const zones = (h.metrics?.finishes?.zones ?? []).filter(
  z => z.role === 'accent' && z.material === 'wood' && z.wall === door.wall && Number(z.exposed) > 0,
 );
 const covering = zones.find(
  z =>
   z.from <= door.u - door.width / 2 + EPS &&
   z.to >= door.u + door.width / 2 - EPS &&
   z.bottom <= door.b + EPS &&
   z.top >= door.t - EPS,
 );
 const wallInfo = (h.metrics?.finishes?.walls ?? []).find(w => w.wall === door.wall);
 const mainLeft = Number(wallInfo?.visible?.main ?? 0);
 const exposedMain = Number(h.metrics?.finishes?.exposedMain ?? 0);
 const met =
  h.c.finish === 'entry' &&
  h.c.secondary === 'wood' &&
  Boolean(covering) &&
  mainLeft > 0 &&
  exposedMain > 0;
 return {met, accentMainDelta: covering?.main?.delta ?? null};
}

function roofGeomSignature(h) {
 return [
  h.c.roof,
  h.planes,
  h.roofForm?.triangles ?? null,
  h.blocks.map(b => b.planes),
 ];
}

function recommendationScore(checks, covered, wood, accentMainDelta) {
 if (!Array.isArray(checks) || checks.length !== 3) {
  throw new Error(`checks must have length 3, got ${JSON.stringify(checks)}`);
 }
 const zeroChecks = checks.filter(c => c === 0).length;
 const distinctAccent = wood && Number.isFinite(accentMainDelta) && accentMainDelta > 0;
 return zeroChecks + Number(Boolean(covered)) + Number(distinctAccent);
}

function comboFail(roofTarget, fields, reason) {
 return {
  meta: {
   roof: roofTarget,
   wood: true,
   ok: false,
   reason,
   goals: 0,
   score: 0,
   checks: [],
   covered: false,
   fields,
   hash: '',
  },
  project: null,
 };
}

export function rankCandidates(candidates) {
 let bestIdx = null;
 let best = null;
 for (let i = 0; i < candidates.length; i++) {
  const c = candidates[i];
  if (!c.ok) continue;
  if (best === null) {
   bestIdx = i;
   best = c;
   continue;
  }
  if (c.goals !== best.goals) {
   if (c.goals > best.goals) {
    bestIdx = i;
    best = c;
   }
   continue;
  }
  if (c.score !== best.score) {
   if (c.score > best.score) {
    bestIdx = i;
    best = c;
   }
   continue;
  }
  if (c.fields.length < best.fields.length) {
   bestIdx = i;
   best = c;
  }
 }
 return bestIdx;
}

function mergeRoofAndWood(roofProject, woodProject) {
 const ab = structuredClone(roofProject);
 ab.input.secondary = woodProject.input.secondary;
 ab.input.finish = woodProject.input.finish;

 const ba = structuredClone(woodProject);
 for (const k of ['roof', 'gableForm', 'rise', 'fold', 'order', 'decor']) {
  if (Object.hasOwn(roofProject.input, k)) ba.input[k] = structuredClone(roofProject.input[k]);
  else delete ba.input[k];
 }
 if (!same(ab, ba)) throw new Error('Несовпадение объединения roof+wood и wood+roof');
 return ab;
}

function verifiedWinner(houseId, ctx, job, options) {
 if (!job || job.winner === null) return null;
 const list = options(structuredClone(ctx.project), job.target);
 const expectedOpt = list[job.winner];
 const trial = job.trials?.[job.winner];
 if (!expectedOpt || !same(job.project, expectedOpt.project)) {
  throw new Error(`${houseId}/${job.target}: победитель не совпадает с options[${job.winner}]`);
 }
 if (!trial || trial.ok !== true || trial.met !== true) {
  throw new Error(`${houseId}/${job.target}: победитель не отмечен ok && met`);
 }
 if (trial.name !== expectedOpt.name) {
  throw new Error(`${houseId}/${job.target}: имя победителя ${trial.name} != ${expectedOpt.name}`);
 }
 return {project: job.project, trial};
}

function evalSingleCandidate(ctx, roof, wood, proj, trial, deps) {
 const h = deps.corpusInspect(ctx.lib, proj, ctx.house.card.style, ctx.house.card.id).observed.geometry;
 const drain = inspectDrain(h, {outletsFn: deps.outletsFn, roofAtFn: deps.roofAtFn});
 const checks = trial.signals?.checks;
 const delta = wood ? verifySingleWoodEntry(h).accentMainDelta : null;
 return {
  meta: {
   roof,
   wood,
   ok: true,
   reason: '',
   goals: 1,
   score: recommendationScore(checks, drain.covered, wood, delta),
   checks,
   covered: drain.covered,
   fields: diffFields(ctx.project, proj),
   hash: trial.hash,
  },
  project: proj,
 };
}

function evalComboCandidate(ctx, roofTarget, roofWin, woodWin, refH, deps) {
 const roofH = deps.corpusInspect(ctx.lib, roofWin.project, ctx.house.card.style, ctx.house.card.id).observed.geometry;
 const roofSig = roofGeomSignature(roofH);
 const merged = mergeRoofAndWood(roofWin.project, woodWin.project);
 const fields = diffFields(ctx.project, merged);
 const ev = deps.evaluate(ctx, structuredClone(merged), ['roof', 'secondary', 'finish']);
 if (!ev || !ev.ok) {
  return comboFail(roofTarget, fields, ev?.reason || 'отказ проверки');
 }
 if (!ev.hash || ev.hash === ctx.base.hash) {
  return comboFail(roofTarget, fields, 'результат совпадает с исходником');
 }
 if (ev.hash === roofWin.trial.hash || ev.hash === woodWin.trial.hash) {
  return comboFail(roofTarget, fields, 'результат совпадает с одиночной правкой');
 }
 const h = deps.corpusInspect(ctx.lib, merged, ctx.house.card.style, ctx.house.card.id).observed.geometry;
 try {
  deps.check31(h, refH);
 } catch (err) {
  if (!isRefusalError(err)) throw err;
  return comboFail(roofTarget, fields, err.message);
 }
 const woodCheck = verifySingleWoodEntry(h);
 if (!same(roofGeomSignature(h), roofSig)) {
  return comboFail(roofTarget, fields, 'нарушено совпадение геометрии кровли');
 }
 if (!woodCheck.met) {
  return comboFail(roofTarget, fields, 'потерян эффект деревянного акцента у входа');
 }
 const drain = inspectDrain(h, {outletsFn: deps.outletsFn, roofAtFn: deps.roofAtFn});
 const checks = ev.signals?.checks;
 return {
  meta: {
   roof: roofTarget,
   wood: true,
   ok: true,
   reason: '',
   goals: 2,
   score: recommendationScore(checks, drain.covered, true, woodCheck.accentMainDelta),
   checks,
   covered: drain.covered,
   fields,
   hash: ev.hash,
  },
  project: merged,
 };
}

export function bundleHouse(houseId, deps) {
 const {ctx, linkedRow, options} = deps;
 if (linkedRow.id !== houseId || linkedRow.base?.hash !== ctx.base.hash) {
  throw new Error(`${houseId}: несовпадение id или base.hash`);
 }
 const jobByTarget = new Map((linkedRow.jobs ?? []).map(j => [j.target, j]));
 const refH = deps.corpusInspect(ctx.lib, ctx.project, ctx.house.card.style, ctx.house.card.id).observed.geometry;

 const woodWin = verifiedWinner(houseId, ctx, jobByTarget.get('wood'), options);
 const roofWins = [];
 for (const roofTarget of PITCHED_ROOFS) {
  const rw = verifiedWinner(houseId, ctx, jobByTarget.get(roofTarget), options);
  if (rw) roofWins.push({target: roofTarget, win: rw});
 }

 const entries = [];
 if (woodWin) entries.push(evalSingleCandidate(ctx, null, true, woodWin.project, woodWin.trial, deps));
 for (const {target, win} of roofWins) {
  entries.push(evalSingleCandidate(ctx, target, false, win.project, win.trial, deps));
 }
 if (woodWin) {
  for (const {target, win} of roofWins) {
   entries.push(evalComboCandidate(ctx, target, win, woodWin, refH, deps));
  }
 }

 const candidates = entries.map(e => e.meta);
 const winner = rankCandidates(candidates);
 return {
  id: houseId,
  candidates,
  winner,
  project: winner === null ? null : entries[winner].project,
 };
}

function defaultHouseIds() {
 return Array.from({length: 48}, (_, i) => `h${String(i + 1).padStart(2, '0')}`);
}

async function runCli() {
 const args = process.argv.slice(2).filter(a => !a.startsWith('--'));
 const houseIds = args.length ? args : defaultHouseIds();
 const {inspect: corpusInspect} = await import('../../fresh/corpus33/candidate.mjs');
 const {check31} = await import('../../fresh/synth/check31.mjs');
 const {roofAt} = await import('../../fresh/synth/core.mjs');
 const {outlets} = await import('../../fresh/synth/outlets31.mjs');
 const {load} = await import('../../fresh/world33/cases.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../../gf5/measure.mjs');
 const {createContext, evaluate} = await import('../engine.mjs');
 const {options} = await import('./options.mjs');

 const {lib} = load(DEFAULT_SITE);
 const housesDir = resolve(process.cwd(), DEFAULT_HOUSES_DIR);
 const linkedDir = resolve(process.cwd(), DEFAULT_LINKED_ROWS_DIR);
 const outDir = resolve(process.cwd(), DEFAULT_OUT_DIR);
 for (const id of houseIds) {
  const linkedRow = JSON.parse(readFileSync(join(linkedDir, `${id}.json`), 'utf8'));
  const house = loadHouse({id, dir: join(housesDir, id)});
  const ctx = createContext(lib, house);
  const res = bundleHouse(id, {
   ctx,
   linkedRow,
   options,
   evaluate,
   corpusInspect,
   check31,
   outletsFn: outlets,
   roofAtFn: roofAt,
  });
  writeJsonAtomic(join(outDir, `${id}.json`), res);
  const w = res.winner === null ? null : res.candidates[res.winner];
  process.stdout.write(`${id}: winner=${w ? `${w.roof ?? '-'}+wood:${w.wood} g=${w.goals} s=${w.score}` : 'none'}\n`);
 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

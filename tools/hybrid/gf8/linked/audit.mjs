import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {computeTargets} from './run.mjs';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_GF8_ROWS_DIR = 'outputs/gf8/rows';
const DEFAULT_LINKED_ROWS_DIR = 'outputs/gf8-linked/rows';
const DEFAULT_OUT_PATH = 'outputs/gf8-linked/audit.json';
const EPS = 1e-6;
const ALL_TARGETS = ['flat', 'shed', 'hip', 'gable', 'wood'];

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

function readJson(filePath) {
 return JSON.parse(readFileSync(filePath, 'utf8'));
}

function gf8ActionId(target) {
 return target === 'wood' ? 'secondary_wood' : `roof_${target}`;
}

function pickExpectedWinner(trials) {
 let bestIdx = null;
 let best = null;
 for (let i = 0; i < trials.length; i++) {
  const t = trials[i];
  if (!t.ok || !t.met) continue;
  if (
   best === null ||
   (t.clean && !best.clean) ||
   (t.clean === best.clean && t.changedFields.length < best.changedFields.length)
  ) {
   bestIdx = i;
   best = t;
  }
 }
 return bestIdx;
}

function checkWinnerInvariants(houseId, target, baseProject, winnerProject, baseSignals, replayed) {
 const bi = baseProject.input;
 const wi = winnerProject.input;
 if (!same(baseProject.yard, winnerProject.yard)) {
  throw new Error(`${houseId}/${target}: yard changed`);
 }
 for (const key of ['fixed', 'plan', 'material']) {
  if (!same(bi[key], wi[key])) throw new Error(`${houseId}/${target}: input.${key} changed`);
 }
 const ns = replayed.signals;
 if (!ns || !Array.isArray(ns.checks) || !Array.isArray(baseSignals.checks)) {
  throw new Error(`${houseId}/${target}: missing checks`);
 }
 if (ns.checks.some((v, i) => v > baseSignals.checks[i])) {
  throw new Error(`${houseId}/${target}: checks worsened`);
 }
 if (ns.light < baseSignals.light - EPS) {
  throw new Error(`${houseId}/${target}: light worsened`);
 }
 if (ns.outlets < baseSignals.outlets) {
  throw new Error(`${houseId}/${target}: outlets decreased`);
 }
 const lost = replayed.facts?.lostCodes ?? [];
 if (!Array.isArray(lost) || lost.length > 0) {
  throw new Error(`${houseId}/${target}: lostCodes not empty`);
 }
}

function verifyDirectAgainstGf8(houseId, target, directTrial, gf8RowById) {
 const ref = gf8RowById.get(gf8ActionId(target));
 if (!ref) throw new Error(`${houseId}/${target}: missing GF8 row ${gf8ActionId(target)}`);
 if (directTrial.ok && !ref.ok) {
  throw new Error(`${houseId}/${target}: direct ok but GF8 row is !ok`);
 }
 if (directTrial.ok && ref.ok && ref.hash && directTrial.hash !== ref.hash) {
  throw new Error(`${houseId}/${target}: direct hash mismatch with GF8`);
 }
 if (!directTrial.ok && ref.ok && !String(directTrial.reason || '').trim()) {
  throw new Error(`${houseId}/${target}: stricter direct refusal missing reason`);
 }
}

export function auditHouse(houseId, deps) {
 const {lib, house, gf8RowsDir, linkedRowsDir, createContext, options, inspectOption} = deps;
 const gf8Doc = readJson(join(gf8RowsDir, `${houseId}.json`));
 const linkedDoc = readJson(join(linkedRowsDir, `${houseId}.json`));
 if (gf8Doc.id !== houseId || linkedDoc.id !== houseId) {
  throw new Error(`${houseId}: id mismatch (gf8=${gf8Doc.id}, linked=${linkedDoc.id})`);
 }
 const ctx = createContext(lib, house);

 if (!ctx?.base?.hash || ctx.base.hash !== gf8Doc.base?.hash || ctx.base.hash !== linkedDoc.base?.hash) {
  throw new Error(`${houseId}: base.hash mismatch`);
 }
 const expectedTargets = computeTargets(ctx.project.input.roof);
 const actualTargets = linkedDoc.jobs.map(j => j.target);
 if (actualTargets.length !== 4 || new Set(actualTargets).size !== 4 || !same([...actualTargets].sort(), [...expectedTargets].sort())) {
  throw new Error(`${houseId}: invalid targets ${JSON.stringify(actualTargets)}`);
 }

 const gf8RowById = new Map(gf8Doc.rows.map(r => [r.id, r]));
 const jobSummaries = [];

 for (const job of linkedDoc.jobs) {
  const {target, trials, winner, project} = job;
  if (!Array.isArray(trials) || trials.length === 0) {
   throw new Error(`${houseId}/${target}: empty trials`);
  }
  const optList = options(structuredClone(ctx.project), target);
  if (trials[0].name !== 'direct') throw new Error(`${houseId}/${target}: first trial must be direct`);
  const expectedTrialsLen = trials[0].ok && trials[0].met ? 1 : optList.length;
  if (trials.length !== expectedTrialsLen) {
   throw new Error(
    `${houseId}/${target}: trials length mismatch (${trials.length} != ${expectedTrialsLen})`,
   );
  }
  for (let i = 0; i < trials.length; i++) {
   if (trials[i].name !== optList[i].name) {
    throw new Error(
     `${houseId}/${target}: trial[${i}] name mismatch (${trials[i].name} != ${optList[i].name})`,
    );
   }
  }
  verifyDirectAgainstGf8(houseId, target, trials[0], gf8RowById);

  const expectedWinner = pickExpectedWinner(trials);
  if (winner !== expectedWinner) {
   throw new Error(`${houseId}/${target}: winner mismatch (${winner} != ${expectedWinner})`);
  }
  if (winner === null) {
   if (project !== null) throw new Error(`${houseId}/${target}: expected null project for no winner`);
  } else {
   if (!optList[winner] || !same(project, optList[winner].project)) {
    throw new Error(`${houseId}/${target}: winner project does not match options[${winner}]`);
   }
   const winTrial = trials[winner];
   if (
    typeof winTrial.ok !== 'boolean' ||
    typeof winTrial.met !== 'boolean' ||
    typeof winTrial.clean !== 'boolean' ||
    !winTrial.ok ||
    !winTrial.met
   ) {
    throw new Error(`${houseId}/${target}: invalid winner flags`);
   }
   const replayed = inspectOption(ctx, structuredClone(project), target);
   for (const key of ['ok', 'met', 'clean', 'hash']) {
    if (replayed[key] !== winTrial[key]) {
     throw new Error(`${houseId}/${target}: replay mismatch on ${key}`);
    }
   }
   if (!same(replayed.signals, winTrial.signals) || !same(replayed.facts, winTrial.facts)) {
    throw new Error(`${houseId}/${target}: replay mismatch on signals/facts`);
   }
   checkWinnerInvariants(houseId, target, ctx.project, project, ctx.base.signals, replayed);
  }

  const directMet = Boolean(trials[0].ok && trials[0].met);
  const linkedMet = winner !== null;
  const clean = winner !== null && Boolean(trials[winner].clean);
  jobSummaries.push({
   target,
   directMet,
   linkedMet,
   clean,
   newSuccess: !directMet && linkedMet,
   trialsCount: trials.length,
   refusalsCount: trials.filter(t => !t.ok).length,
   winnerName: winner === null ? null : trials[winner].name,
  });
 }
 return {id: houseId, jobs: jobSummaries};
}

function emptyBucket() {
 return {jobs: 0, directMet: 0, linkedMet: 0, clean: 0, trials: 0, newSuccesses: 0, refusals: 0};
}

function accumulate(bucket, j) {
 bucket.jobs++;
 bucket.directMet += Number(j.directMet);
 bucket.linkedMet += Number(j.linkedMet);
 bucket.clean += Number(j.clean);
 bucket.trials += j.trialsCount;
 bucket.newSuccesses += Number(j.newSuccess);
 bucket.refusals += j.refusalsCount;
}

export function buildAudit(houseIds, deps) {
 const totals = emptyBucket();
 const byTarget = Object.fromEntries(ALL_TARGETS.map(t => [t, emptyBucket()]));
 const houses = [];
 for (const id of houseIds) {
  const house = deps.house ?? deps.loadHouse(id);
  const result = auditHouse(id, {...deps, house});
  houses.push(result);
  for (const j of result.jobs) {
   accumulate(totals, j);
   accumulate(byTarget[j.target], j);
  }
 }
 const summary = {housesCount: houseIds.length, totals, byTarget, houses};
 writeJsonAtomic(deps.outPath, summary);
 return summary;
}

async function runCli() {
 const ids = Array.from({length: 48}, (_, i) => `h${String(i + 1).padStart(2, '0')}`);
 const {load} = await import('../../fresh/world33/cases.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../../gf5/measure.mjs');
 const {createContext} = await import('../engine.mjs');
 const {options} = await import('./options.mjs');
 const {inspectOption} = await import('./check.mjs');

 const {lib} = load(DEFAULT_SITE);
 const housesDir = resolve(process.cwd(), DEFAULT_HOUSES_DIR);
 const summary = buildAudit(ids, {
  lib,
  loadHouse: id => loadHouse({id, dir: join(housesDir, id)}),
  gf8RowsDir: resolve(process.cwd(), DEFAULT_GF8_ROWS_DIR),
  linkedRowsDir: resolve(process.cwd(), DEFAULT_LINKED_ROWS_DIR),
  outPath: resolve(process.cwd(), DEFAULT_OUT_PATH),
  createContext,
  options,
  inspectOption,
 });
 process.stdout.write(
  `GF8-linked audit ok: ${summary.housesCount} houses, direct=${summary.totals.directMet}, ` +
  `linked=${summary.totals.linkedMet}, clean=${summary.totals.clean}, new=${summary.totals.newSuccesses}\n`,
 );
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

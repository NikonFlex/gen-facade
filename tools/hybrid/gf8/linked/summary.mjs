import assert from 'node:assert/strict';
import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {rankCandidates} from './bundle.mjs';

const DEFAULT_BASE_DIR = 'outputs/gf8-linked';
const ALL_TARGETS = ['flat', 'shed', 'hip', 'gable', 'wood'];
const ROOF_TARGETS = new Set(['flat', 'shed', 'hip', 'gable']);

const readJson = p => JSON.parse(readFileSync(p, 'utf8'));

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

const emptyLinkedBucket = () => ({
 jobs: 0,
 directMet: 0,
 directClean: 0,
 linkedMet: 0,
 clean: 0,
 trials: 0,
 newSuccesses: 0,
 refusals: 0,
});

const emptyDrainBucket = () => ({
 expectedJobs: 0,
 checkedRows: 0,
 beforeCovered: 0,
 afterCovered: 0,
 zeroOutletsBefore: 0,
 zeroOutletsAfter: 0,
});

const isCleanChecks = checks => Array.isArray(checks) && checks.length === 3 && checks.every(c => c === 0);

function checkBucketMatchesAudit(label, actual, expected) {
 for (const key of ['jobs', 'directMet', 'linkedMet', 'clean', 'trials', 'newSuccesses', 'refusals']) {
  assert.equal(actual[key], expected?.[key], `audit mismatch ${label}.${key}`);
 }
}

function summarizeLinked(ids, rowsMap, audit) {
 assert.equal(audit.housesCount, ids.length, 'audit housesCount mismatch');
 assert.deepEqual(
  (audit.houses ?? []).map(h => h.id).sort(),
  [...ids].sort(),
  'audit house ids mismatch',
 );
 const totals = emptyLinkedBucket();
 const byTarget = Object.fromEntries(ALL_TARGETS.map(t => [t, emptyLinkedBucket()]));

 for (const id of ids) {
  const doc = rowsMap[id];
  assert.equal(doc?.id, id, `rows id mismatch: ${id}`);
  for (const job of doc.jobs ?? []) {
   const trials = job.trials ?? [];
   const d = trials[0];
   assert.ok(d && d.name === 'direct', `${id}/${job.target}: first trial must be direct`);
   const directMet = Boolean(d.ok && d.met);
   const directClean = Boolean(directMet && d.clean);
   const linkedMet = job.winner !== null;
   const winTrial = linkedMet ? trials[job.winner] : null;
   if (linkedMet) assert.ok(winTrial && winTrial.ok && winTrial.met, `${id}/${job.target}: bad winner`);
   const clean = Boolean(winTrial && winTrial.clean);
   const refusals = trials.filter(t => !t.ok).length;
   for (const b of [totals, byTarget[job.target]]) {
    b.jobs++;
    b.directMet += Number(directMet);
    b.directClean += Number(directClean);
    b.linkedMet += Number(linkedMet);
    b.clean += Number(clean);
    b.trials += trials.length;
    b.newSuccesses += Number(!directMet && linkedMet);
    b.refusals += refusals;
   }
  }
 }

 checkBucketMatchesAudit('totals', totals, audit.totals);
 for (const t of ALL_TARGETS) {
  checkBucketMatchesAudit(`byTarget.${t}`, byTarget[t], audit.byTarget?.[t]);
 }
 return {totals, byTarget};
}

function summarizeDrain(ids, rowsMap, drainMap) {
 const totals = emptyDrainBucket();
 const byTarget = Object.fromEntries([...ROOF_TARGETS].map(t => [t, emptyDrainBucket()]));

 for (const id of ids) {
  const rowDoc = rowsMap[id];
  const drainDoc = drainMap[id];
  assert.equal(drainDoc?.id, id, `drain id mismatch: ${id}`);
  const expectedByTarget = new Map();
  for (const job of rowDoc.jobs ?? []) {
   if (!ROOF_TARGETS.has(job.target) || job.winner !== null) continue;
   const idx = (job.trials ?? []).findIndex(t => t && t.ok === false && t.reason === 'outlets');
   if (idx >= 0) expectedByTarget.set(job.target, idx);
  }
  const seen = new Set();
  for (const dr of drainDoc.rows ?? []) {
   assert.ok(expectedByTarget.has(dr.target), `${id}/${dr.target}: unexpected drain row`);
   assert.ok(!seen.has(dr.target), `${id}/${dr.target}: duplicate drain row`);
   seen.add(dr.target);
   assert.equal(dr.index, expectedByTarget.get(dr.target), `${id}/${dr.target}: wrong drain index`);
   const b = byTarget[dr.target];
   for (const x of [totals, b]) {
    x.checkedRows++;
    x.beforeCovered += Number(Boolean(dr.before?.covered));
    x.afterCovered += Number(Boolean(dr.after?.covered));
    x.zeroOutletsBefore += Number((dr.before?.outlets?.length ?? 0) === 0);
    x.zeroOutletsAfter += Number((dr.after?.outlets?.length ?? 0) === 0);
   }
  }
  assert.equal(seen.size, expectedByTarget.size, `${id}: incomplete drain rows`);
  for (const target of expectedByTarget.keys()) {
   totals.expectedJobs++;
   byTarget[target].expectedJobs++;
  }
 }
 return {...totals, byTarget};
}

function summarizeBundle(ids, bundleMap) {
 let full = 0;
 let partial = 0;
 let none = 0;
 let goalsAchieved = 0;
 let combosTotal = 0;
 let combosOk = 0;
 let changedWithoutScore = 0;
 let fullClean = 0;
 let fullCleanCovered = 0;
 let cleanCoveredAll = 0;
 const fullIds = [];

 for (const id of ids) {
  const doc = bundleMap[id];
  assert.equal(doc?.id, id, `bundle id mismatch: ${id}`);
  const cands = doc.candidates ?? [];
  const expectedWinner = rankCandidates(cands);
  assert.equal(doc.winner, expectedWinner, `${id}: bundle winner mismatch`);
  const noScoreWinner = rankCandidates(cands.map(c => ({...c, score: 0})));
  if (noScoreWinner !== doc.winner) changedWithoutScore++;

  for (const c of cands) {
   if (c.roof !== null && c.wood === true) {
    combosTotal++;
    if (c.ok) combosOk++;
   }
  }
  if (doc.winner === null) {
   none++;
   continue;
  }
  const win = cands[doc.winner];
  assert.ok(win && win.ok === true, `${id}: winner candidate is not ok`);
  goalsAchieved += Number(win.goals);
  const clean = isCleanChecks(win.checks);
  const covered = Boolean(win.covered);
  if (clean && covered) cleanCoveredAll++;
  if (win.goals === 2) {
   full++;
   fullIds.push(id);
   if (clean) fullClean++;
   if (clean && covered) fullCleanCovered++;
  } else if (win.goals === 1) {
   partial++;
  } else {
   none++;
  }
 }
 return {
  full,
  partial,
  none,
  goalsAchieved,
  goalsPossible: ids.length * 2,
  combosTotal,
  combosOk,
  changedWithoutScore,
  fullClean,
  fullCleanCovered,
  cleanCoveredAll,
  fullIds,
 };
}

export function buildSummary({ids, rowsMap, drainMap, bundleMap, audit}) {
 return {
  housesCount: ids.length,
  linked: summarizeLinked(ids, rowsMap, audit),
  drain: summarizeDrain(ids, rowsMap, drainMap),
  bundle: summarizeBundle(ids, bundleMap),
 };
}

function runCli() {
 const baseDir = resolve(process.cwd(), DEFAULT_BASE_DIR);
 const ids = Array.from({length: 48}, (_, i) => `h${String(i + 1).padStart(2, '0')}`);
 const rowsMap = Object.fromEntries(ids.map(id => [id, readJson(join(baseDir, 'rows', `${id}.json`))]));
 const drainMap = Object.fromEntries(ids.map(id => [id, readJson(join(baseDir, 'drain', `${id}.json`))]));
 const bundleMap = Object.fromEntries(ids.map(id => [id, readJson(join(baseDir, 'bundle', `${id}.json`))]));
 const audit = readJson(join(baseDir, 'audit.json'));
 const summary = buildSummary({ids, rowsMap, drainMap, bundleMap, audit});
 const outPath = join(baseDir, 'summary.json');
 writeJsonAtomic(outPath, summary);
 process.stdout.write(
  `GF8-linked summary ok: full=${summary.bundle.full} partial=${summary.bundle.partial} ` +
  `none=${summary.bundle.none} goals=${summary.bundle.goalsAchieved}/${summary.bundle.goalsPossible} ` +
  `drain=${summary.drain.checkedRows}/${summary.drain.expectedJobs}\n`,
 );
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 try {
  runCli();
 } catch (err) {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 }
}

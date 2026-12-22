import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';

const EPS = 1e-5;
const PICK_KEYS = ['direct', 'customer', 'weighted', 'pareto'];
const EXPECTED_JOBS = ['roof', 'color', 'garden'];
const ALLOWED_FIELDS = {
 roof: new Set([
  'input.roof',
  'input.order',
  'input.fold',
  'input.rise',
  'input.gableForm',
  'input.decor',
  'input.secondary',
  'input.finish',
  'input.bands',
 ]),
 color: new Set([
  'input.theme',
  'input.colors',
  'input.secondary',
  'input.finish',
  'input.bands',
 ]),
 garden: new Set(['input.fixed', 'yard.garden']),
};

function near(a, b, label) {
 assert.ok(Number.isFinite(a) && Number.isFinite(b), `Missing/non-finite number: ${label}`);
 assert.ok(Math.abs(a - b) <= EPS, `Float mismatch for ${label}: ${a} != ${b}`);
}

function patchFields(patch) {
 return Object.entries(patch).flatMap(([sec, diff]) =>
  [...Object.keys(diff?.set ?? {}), ...(diff?.del ?? [])].map(k => `${sec}.${k}`),
 );
}

function verifyTrialFieldsPresent(trial, tag) {
 for (const key of ['ok', 'hash', 'signals', 'facts', 's', 'a', 'fields', 'patch']) {
  assert.ok(Object.hasOwn(trial, key) && trial[key] !== undefined, `${tag}: missing field ${key}`);
 }
 assert.equal(trial.ok, true, `${tag}: picked trial must be ok=true`);
 assert.ok(typeof trial.hash === 'string' && trial.hash.length > 0, `${tag}: empty hash`);
 assert.ok(trial.signals && typeof trial.signals === 'object', `${tag}: invalid signals`);
 assert.ok(trial.facts && typeof trial.facts === 'object', `${tag}: invalid facts`);
 assert.ok(trial.patch && typeof trial.patch === 'object', `${tag}: invalid patch`);
 assert.ok(Array.isArray(trial.fields), `${tag}: invalid fields`);
 assert.ok(Number.isFinite(trial.s) && Number.isFinite(trial.a), `${tag}: missing/non-finite s or a`);
}

function expectedCustomerPick(trials) {
 let bestIdx = -1;
 let best = null;
 for (let i = 0; i < trials.length; i++) {
  const t = trials[i];
  if (!t.ok) continue;
  if (
   best === null ||
   t.s > best.s + EPS ||
   (Math.abs(t.s - best.s) <= EPS && t.a > best.a + EPS) ||
   (Math.abs(t.s - best.s) <= EPS && Math.abs(t.a - best.a) <= EPS && t.fields.length < best.fields.length)
  ) {
   bestIdx = i;
   best = t;
  }
 }
 return bestIdx;
}

export function auditDoc(doc, ctx, deps) {
 assert.ok(doc && typeof doc === 'object', 'doc must be an object');
 assert.ok(ctx && ctx.project && ctx.base?.hash, 'invalid context');
 assert.ok(same(doc.project, ctx.project), `${doc.id}: doc.project does not match source project`);
 assert.ok(Array.isArray(doc.jobs) && doc.jobs.length === EXPECTED_JOBS.length, `${doc.id}: expected 3 jobs`);

 const jobIds = doc.jobs.map(j => j.id);
 assert.deepEqual([...jobIds].sort(), [...EXPECTED_JOBS].sort(), `${doc.id}: invalid job ids`);

 let selected = 0;
 let replayed = 0;

 for (const job of doc.jobs) {
  const tag = `${doc.id}/${job.id}`;
  const trials = job.trials;
  assert.ok(Array.isArray(trials) && trials.length >= 1, `${tag}: empty trials`);
  assert.equal(trials[0].label, 'Исходник', `${tag}: trials[0] must be base`);
  assert.equal(trials[0].ok, true, `${tag}: base trial must be ok`);
  assert.equal(trials[0].hash, ctx.base.hash, `${tag}: base hash mismatch`);
  assert.deepEqual(trials[0].fields, [], `${tag}: base trial must have empty fields`);

  assert.ok(job.picks && typeof job.picks === 'object', `${tag}: missing picks`);
  const uniqueIndices = new Set();
  for (const method of PICK_KEYS) {
   assert.ok(Object.hasOwn(job.picks, method), `${tag}: missing pick ${method}`);
   const idx = job.picks[method];
   assert.ok(Number.isInteger(idx) && idx >= 0 && idx < trials.length, `${tag}: invalid pick ${method}=${idx}`);
   verifyTrialFieldsPresent(trials[idx], `${tag}[${method}:${idx}]`);
   selected++;
   uniqueIndices.add(idx);
  }

  const expCustomer = expectedCustomerPick(trials);
  assert.equal(
   job.picks.customer,
   expCustomer,
   `${tag}: customer pick mismatch (${job.picks.customer} != ${expCustomer})`,
  );

  const allowed = ALLOWED_FIELDS[job.id];
  const seenProjects = new Set();
  for (const idx of uniqueIndices) {
   const trial = trials[idx];
   const candidate = deps.applyPatch(ctx.project, trial.patch);
   const recomputedPatch = deps.computePatch(ctx.project, candidate);
   const actualFields = patchFields(recomputedPatch).sort();
   assert.deepEqual([...trial.fields].sort(), actualFields, `${tag}[${idx}]: fields mismatch`);
   for (const field of actualFields) {
    assert.ok(allowed.has(field), `${tag}[${idx}]: forbidden field ${field}`);
   }
   const pKey = JSON.stringify(candidate);
   if (seenProjects.has(pKey)) continue;
   seenProjects.add(pKey);

   const fresh = deps.measure(ctx, candidate, job.id);
   assert.equal(fresh.ok, true, `${tag}[${idx}]: replay refused (${fresh.reason})`);
   assert.equal(fresh.hash, trial.hash, `${tag}[${idx}]: replay hash mismatch`);
   assert.ok(same(fresh.signals, trial.signals), `${tag}[${idx}]: replay signals mismatch`);
   assert.ok(same(fresh.facts, trial.facts), `${tag}[${idx}]: replay facts mismatch`);
   const sc = deps.score(job.id, fresh, ctx.base.signals);
   near(sc.s, trial.s, `${tag}[${idx}].s`);
   near(sc.a, trial.a, `${tag}[${idx}].a`);
   replayed++;
  }
 }

 return {id: doc.id, selected, replayed, ok: true};
}

async function runCli() {
 const ids = process.argv.slice(2);
 if (!ids.length) {
  throw new TypeError('Usage: node tools/hybrid/gf82/audit.mjs <id1> [id2 ...]');
 }
 const {load} = await import('../fresh/world33/cases.mjs');
 const {DEFAULT_SITE} = await import('../gf5/measure.mjs');
 const {applyPatch, computePatch} = await import('../gf8/gallery/patch.mjs');
 const {score} = await import('./choice.mjs');
 const {measure} = await import('./inspect.mjs');
 const {context} = await import('./run.mjs');

 const root = process.env.GF82_ROWS || 'outputs/gf82/rows';
 const {lib} = load(DEFAULT_SITE);
 for (const id of ids) {
  const doc = JSON.parse(readFileSync(`${root}/${id}.json`, 'utf8'));
  assert.equal(doc.id, id, `id mismatch in ${root}/${id}.json`);
  const ctx = context(lib, id);
  const res = auditDoc(doc, ctx, {measure, score, applyPatch, computePatch});
  process.stdout.write(`${JSON.stringify(res)}\n`);
 }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

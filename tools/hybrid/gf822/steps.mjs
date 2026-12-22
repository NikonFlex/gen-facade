import assert from 'node:assert/strict';
import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {menu, rank} from './menu.mjs';

const EPS = 1e-6;
const EXPECTED_OPTIONS = menu();
const DEFAULT_IDS = Array.from({length: 48}, (_, i) => `601-h${String(i + 1).padStart(2, '0')}`);
const FORWARD = ['width', 'shutters', 'finish'];
const REVERSE = ['finish', 'shutters', 'width'];
const GOAL_CONFIG = {
  width: {fixed: ['theme', 'code', 'scale', 'fold'], total: 5},
  shutters: {fixed: ['cm', 'group', 'theme'], total: 7},
  finish: {fixed: ['cm', 'group', 'code', 'scale', 'fold'], total: 3},
};

function validateDoc(doc) {
  assert(doc && typeof doc.id === 'string' && doc.id.length > 0, 'Invalid house id');
  assert(Array.isArray(doc.rows) && doc.rows.length === EXPECTED_OPTIONS.length, `Expected ${EXPECTED_OPTIONS.length} rows in ${doc.id}`);
  for (let i = 0; i < EXPECTED_OPTIONS.length; i++) {
    assert(same(doc.rows[i]?.option, EXPECTED_OPTIONS[i]), `Option mismatch at ${doc.id}#${i}`);
  }
  const {base, best} = doc.picks ?? {};
  assert(Number.isInteger(base) && doc.rows[base]?.ok === true, `Invalid base pick in ${doc.id}`);
  assert(Number.isInteger(best) && doc.rows[best]?.ok === true, `Invalid best pick in ${doc.id}`);
  assert.equal(rank(doc.rows), best, `Recorded best pick disagrees with menu.rank in ${doc.id}`);
}

function stepCandidates(rows, current, goal) {
  const {fixed, total} = GOAL_CONFIG[goal];
  const curOpt = rows[current].option;
  const candidates = [];
  for (let i = 0; i < rows.length; i++) {
    const opt = rows[i].option;
    if (fixed.every(k => opt[k] === curOpt[k])) candidates.push(i);
  }
  assert.equal(candidates.length, total, `Unexpected candidate count for ${goal}`);
  assert(candidates.includes(current), `Current pick missing from ${goal} candidates`);
  return candidates;
}

export function greedy(doc, order) {
  validateDoc(doc);
  const {rows, picks} = doc;
  let current = picks.base;
  const steps = [];
  for (const goal of order) {
    const candidates = stepCandidates(rows, current, goal);
    const allowed = new Set(candidates);
    const newIndices = candidates.filter(i => i !== current);
    const choice = rank(rows.map((r, i) => (allowed.has(i) ? r : null)));
    assert(choice >= 0 && allowed.has(choice) && rows[choice].ok === true, `Invalid step choice for ${doc.id}/${goal}`);
    const rejections = newIndices
      .filter(i => !rows[i].ok)
      .map(i => ({index: i, reason: rows[i].reason || 'Отказ проверки', fallback: current}));
    steps.push({goal, start: current, choice, changed: choice !== current, candidates, newIndices, rejections});
    current = choice;
  }
  const newTrials = steps.reduce((sum, s) => sum + s.newIndices.length, 0);
  assert.equal(newTrials, 12, `Expected 12 new trials, got ${newTrials}`);
  const bestRow = rows[picks.best];
  const pickRow = rows[current];
  assert(rank([bestRow, pickRow]) !== 1 && pickRow.s <= bestRow.s + EPS, `Greedy exceeded best on ${doc.id}`);
  return {
    id: doc.id, base: picks.base, best: picks.best, pick: current,
    matchesBest: current === picks.best, lostByS: pickRow.s < bestRow.s - EPS,
    s: pickRow.s, a: pickRow.a, bestS: bestRow.s, bestA: bestRow.a, newTrials, steps,
  };
}

function summarizeOrder(docs, order) {
  const cases = docs.map(doc => greedy(doc, order));
  const mean = key => cases.reduce((sum, c) => sum + c[key], 0) / cases.length;
  const losers = cases
    .filter(c => c.lostByS)
    .map(c => ({id: c.id, pick: c.pick, best: c.best, s: c.s, bestS: c.bestS, deltaS: c.s - c.bestS}));
  return {
    order, newTrials: 12,
    matchesBest: cases.filter(c => c.matchesBest).length,
    meanS: mean('s'), meanA: mean('a'),
    full: cases.filter(c => c.s >= 100 - EPS).length,
    lostByS: losers.length,
    loserIds: losers.map(x => x.id),
    losers, cases,
  };
}

export function analyze(docs) {
  assert(Array.isArray(docs) && docs.length > 0, 'No house docs provided');
  for (const doc of docs) validateDoc(doc);
  const bestRows = docs.map(d => d.rows[d.picks.best]);
  const best = {
    meanS: bestRows.reduce((sum, r) => sum + r.s, 0) / bestRows.length,
    meanA: bestRows.reduce((sum, r) => sum + r.a, 0) / bestRows.length,
    full: bestRows.filter(r => r.s >= 100 - EPS).length,
  };
  return {houses: docs.length, newTrials: 12, best, forward: summarizeOrder(docs, FORWARD), reverse: summarizeOrder(docs, REVERSE)};
}

function saveAtomic(outPath, data) {
  mkdirSync(dirname(outPath), {recursive: true});
  const tmp = `${outPath}.${process.pid}.tmp`;
  writeFileSync(tmp, JSON.stringify(data, null, 2) + '\n');
  renameSync(tmp, outPath);
}

export function runSteps(rowsDir = 'outputs/gf822/rows', outPath = 'outputs/gf822/steps.json', ids = DEFAULT_IDS) {
  const docs = ids.map(id => {
    const doc = JSON.parse(readFileSync(join(rowsDir, `${id}.json`), 'utf8'));
    assert.equal(doc.id, id, `Mismatched house id in ${id}.json`);
    return doc;
  });
  const report = analyze(docs);
  saveAtomic(outPath, report);
  return report;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const report = runSteps();
  console.log(JSON.stringify({
    houses: report.houses,
    best: report.best,
    forward: {matchesBest: report.forward.matchesBest, meanS: report.forward.meanS, meanA: report.forward.meanA, full: report.forward.full, lostByS: report.forward.lostByS},
    reverse: {matchesBest: report.reverse.matchesBest, meanS: report.reverse.meanS, meanA: report.reverse.meanA, full: report.reverse.full, lostByS: report.reverse.lostByS},
  }));
}

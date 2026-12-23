import assert from 'node:assert/strict';
import {existsSync, mkdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {openHouse, read, root, row, save} from './data.mjs';
import {projectFor, trial} from './engine.mjs';
import {play} from './play.mjs';

export function actionKey(action) {
 const {dw, up, scope, material, theme} = action;
 return JSON.stringify({dw, up, scope, material, theme});
}

export function indexTrials(plans, record) {
 const cache = new Map();
 if (!plans || !record) return cache;
 assert.equal(plans.length, record.traces.length);
 for (let i = 0; i < plans.length; i++) {
  const {methods} = plans[i];
  const traceMap = record.traces[i];
  for (const [name, trace] of Object.entries(traceMap)) {
   const actions = methods[name];
   if (!actions) continue;
   for (let k = 0; k < trace.length; k++) {
    const key = actionKey(actions[k]);
    if (!cache.has(key)) cache.set(key, trace[k]);
   }
  }
 }
 return cache;
}

export function simulateFixed(id, base, fixedPlans, options = {}) {
 const {trialCache = new Map(), runTrial, inputOf} = options;
 const evalCache = new Map();
 let reused = 0;
 function measure(action) {
  const aKey = actionKey(action);
  if (trialCache.has(aKey)) {
   reused++;
   return trialCache.get(aKey);
  }
  const iKey = JSON.stringify(inputOf(action));
  if (!evalCache.has(iKey)) evalCache.set(iKey, runTrial(action));
  return evalCache.get(iKey);
 }
 const traces = fixedPlans.map(({job, order}) => play(base, job, order, measure));
 return {id, traces, unique: evalCache.size, reused};
}

function loadHouseTrialCache(id) {
 const trialPath = `trials/${id}.json`;
 if (!existsSync(root + 'order.json') || !existsSync(root + trialPath)) return new Map();
 const allPlans = read('order.json');
 const record = read(trialPath);
 if (!allPlans[id] || record.id !== id) return new Map();
 return indexTrials(allPlans[id], record);
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
 const [part = '0', total = '1'] = process.argv.slice(2);
 const fixedPlans = read('fixed-order.json');
 mkdirSync(root + 'fixed', {recursive: true});
 for (const [i, item] of read('test.json').entries()) {
  const file = `fixed/${item.id}.json`;
  if (i % +total !== +part || existsSync(root + file)) continue;
  const start = Date.now();
  const state = openHouse(item);
  const doc = read(`test/${item.id}.json`);
  assert.deepEqual(row(state.base), doc.base);
  const trialCache = loadHouseTrialCache(item.id);
  const data = simulateFixed(item.id, doc.base, fixedPlans, {
   trialCache,
   runTrial: action => row(trial(state, action)),
   inputOf: action => projectFor(state, action).input,
  });
  save(file, data);
  console.log(item.id, Date.now() - start, data.unique, data.reused);
 }
}

import assert from 'node:assert/strict';
import {copyFileSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {inspect} from '../fresh/corpus33/candidate.mjs';
import {elevation21, sheet} from '../fresh/synth/core.mjs';
import {computeMaterialized} from '../gf8/engine.mjs';
import {openHouse} from '../gf9/data.mjs';
import {walls} from '../gf91/render.mjs';
import {judge} from './judge.mjs';
import {paint} from './scan.mjs';

export const ROOT = 'outputs/gf10/';
export const WEB = `${ROOT}gallery/`;
export const METHODS = ['base', 'edit', 'axes', 'design'];

const ASSETS = ['index.html', 'style.css', 'view.js'];
const ASSETS_DEFAULT = fileURLToPath(new URL('./', import.meta.url));
const CHECK_KEYS = ['hash', 'lux', 'flags', 'privateRays', 'windows', 'outside'];
const readJson = (rootDir, file) => JSON.parse(readFileSync(join(rootDir, file), 'utf8'));

function saveJson(rootDir, file, value) {
 const path = join(rootDir, file);
 assert(!existsSync(path));
 writeFileSync(`${path}.part`, JSON.stringify(value), {flag: 'wx'});
 renameSync(`${path}.part`, path);
}

function projectForPick(state, doc, job, pick) {
 if (pick.index === null) return state.ctx.project;
 const option = doc.options[pick.index];
 assert(option && Array.isArray(option.fixed), `Нет варианта ${pick.index}`);
 return paint(state.ctx.project, option.fixed, job.material);
}

function rebuild(state, doc, job, pick) {
 const {ctx} = state;
 const card = ctx.house.card;
 const project = projectForPick(state, doc, job, pick);
 const {observed} = inspect(ctx.lib, project, card.style, card.id);
 assert.equal(computeMaterialized(observed).hash, pick.hash);
 return observed.geometry;
}

function publish(state, doc, job, pick, prefix, webDir) {
 const h = rebuild(state, doc, job, pick);
 const {entry, living} = walls(state);
 const drawings = {
  entry: elevation21(h, h.walls[entry]),
  living: elevation21(h, h.walls[living]),
  sheet: sheet(h),
 };
 const views = {};
 for (const [name, svg] of Object.entries(drawings)) {
  views[name] = `houses/${prefix}-${name}.svg`;
  writeFileSync(join(webDir, views[name]), svg);
 }
 return views;
}

export function checkPick(state, doc, job, pick) {
 if (pick.index === null) {
  const b = state.base;
  const winCount = state.ctx.project.input.fixed.flat().filter(o => o.kind === 'window').length;
  assert.equal(b.hash, pick.hash);
  assert.equal(winCount, pick.windows);
  assert.equal(pick.outside, 0);
  return;
 }
 const expected = doc.options[pick.index]?.outcomes?.[job.material];
 assert(expected?.ok, `Нет успешного исхода для ${pick.index}/${job.material}`);
 const project = projectForPick(state, doc, job, pick);
 const actual = judge(state, project);
 assert(actual.ok, actual.reason);
 for (const k of CHECK_KEYS) assert.deepEqual(actual[k], expected[k], k);
 assert.equal(actual.hash, pick.hash);
 assert.equal(actual.windows, pick.windows);
 assert.equal(actual.outside.length, pick.outside);
}

export function renderHouse(item, doc, jobs, replay, options = {}) {
 const webDir = options.webDir ?? WEB;
 const state = openHouse(item);
 const cache = new Map();
 const output = [];
 for (const job of jobs) {
  const methods = {};
  for (const [name, pick] of Object.entries(job.methods)) {
   if (!cache.has(pick.hash)) {
    if (replay) checkPick(state, doc, job, pick);
    cache.set(pick.hash, publish(state, doc, job, pick, `${item.id}-${cache.size}`, webDir));
   }
   methods[name] = {...pick, views: cache.get(pick.hash)};
  }
  output.push({...job, methods});
 }
 return {id: item.id, count: cache.size, replay, jobs: output};
}

function testHouses(rootDir) {
 const panel = readJson(rootDir, 'panel.json');
 return [
  ...panel.main.map(item => ({split: 'main', item})),
  ...panel.repeat.map(item => ({split: 'repeat', item})),
 ];
}

function validateAndOrderJobs(docs, selectedJobs, webDir) {
 const byId = new Map();
 for (const doc of docs) {
  for (const job of doc.jobs) {
   assert(!byId.has(job.id), `Дубль задания ${job.id}`);
   byId.set(job.id, job);
  }
 }
 assert.equal(byId.size, selectedJobs.length, 'Несовпадение числа заданий');
 return selectedJobs.map(sel => {
  const job = byId.get(sel.id);
  assert(job, `Нет задания ${sel.id}`);
  for (const k of METHODS) assert(Object.hasOwn(job.methods, k), `Нет метода ${k} в ${sel.id}`);
  for (const p of Object.values(job.methods)) {
   for (const file of Object.values(p.views)) assert(existsSync(join(webDir, file)), file);
  }
  return job;
 });
}

export function finish(options = {}) {
 const rootDir = options.rootDir ?? ROOT;
 const webDir = options.webDir ?? join(rootDir, 'gallery/');
 const assetsDir = options.assetsDir ?? ASSETS_DEFAULT;
 const houses = testHouses(rootDir);
 const docs = houses.map(({item}) => readJson(rootDir, `panels/${item.id}.json`));
 const selected = readJson(rootDir, 'selected.json');
 const jobs = validateAndOrderJobs(docs, selected.jobs, webDir);
 mkdirSync(webDir, {recursive: true});
 for (const name of ASSETS) copyFileSync(join(assetsDir, name), join(webDir, name));
 writeFileSync(join(webDir, 'gallery.json'), JSON.stringify({summary: selected.summary, jobs}));
 const sumCount = list => list.reduce((s, d) => s + d.count, 0);
 const stats = {
  houses: docs.length,
  jobs: jobs.length,
  drawn: sumCount(docs),
  replayed: sumCount(docs.filter(d => d.replay)),
 };
 console.log(stats);
 return stats;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 const args = process.argv.slice(2);
 if (args[0] === 'finish') finish();
 else {
  const [split, part = '0', total = '1'] = args;
  assert.equal(split, 'test', 'Usage: node tools/hybrid/gf10/render.mjs <test [part] [total]|finish>');
  mkdirSync(join(WEB, 'houses'), {recursive: true});
  mkdirSync(join(ROOT, 'panels'), {recursive: true});
  const selected = readJson(ROOT, 'selected.json');
  const groups = Object.groupBy(selected.jobs, j => j.id.split('/')[0]);
  for (const [i, {split: srcSplit, item}] of testHouses(ROOT).entries()) {
   const file = `panels/${item.id}.json`;
   if (i % +total !== +part || existsSync(join(ROOT, file))) continue;
   const houseJobs = groups[item.id];
   assert(Array.isArray(houseJobs) && houseJobs.length > 0, `Нет заданий для ${item.id}`);
   const doc = readJson(ROOT, `${srcSplit}/${item.id}.json`);
   const d = renderHouse(item, doc, houseJobs, i % 10 === 0);
   saveJson(ROOT, file, d);
   console.log(item.id, d.count, d.replay);
  }
 }
}

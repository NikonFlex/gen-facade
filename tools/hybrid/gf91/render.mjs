import assert from 'node:assert/strict';
import {copyFileSync, existsSync, mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {inspect} from '../fresh/corpus33/candidate.mjs';
import {elevation21, sheet} from '../fresh/synth/core.mjs';
import {computeMaterialized} from '../gf8/engine.mjs';
import {openHouse, row} from '../gf9/data.mjs';
import {livingWalls, projectFor, trial} from './groups.mjs';

export const ROOT = 'outputs/gf91/';
export const WEB = `${ROOT}gallery/`;
export const METHODS = ['base', 'old', 'fixed', 'global', 'top', 'net'];

const ASSETS = ['index.html', 'view.js', 'style.css'];
const GF9_CSS_DEFAULT = fileURLToPath(new URL('../gf9/style.css', import.meta.url));
const ASSETS_DEFAULT = fileURLToPath(new URL('./', import.meta.url));

const readJson = (rootDir, file) => JSON.parse(readFileSync(join(rootDir, file), 'utf8'));

function saveJson(rootDir, file, value) {
 const path = join(rootDir, file);
 assert(!existsSync(path));
 writeFileSync(`${path}.part`, JSON.stringify(value), {flag: 'wx'});
 renameSync(`${path}.part`, path);
}

function rebuild(state, pick) {
 const {ctx} = state;
 const card = ctx.house.card;
 const project = pick.raw === null ? ctx.project : projectFor(state, pick.raw);
 const {observed} = inspect(ctx.lib, project, card.style, card.id);
 assert.equal(computeMaterialized(observed).hash, pick.hash);
 return observed.geometry;
}

export function walls(state) {
 const livingList = livingWalls(state);
 assert(livingList.length > 0, 'В доме нет стен с окнами гостиной');
 const entry = state.ctx.project.input.fixed.findIndex(xs => xs.some(o => o.kind === 'entry'));
 assert(entry >= 0, 'В доме нет входной двери');
 return {entry, living: livingList[0]};
}

function publish(state, pick, prefix, webDir) {
 const h = rebuild(state, pick);
 const {entry, living} = walls(state);
 const drawings = {
  sheet: sheet(h),
  entry: elevation21(h, h.walls[entry]),
  living: elevation21(h, h.walls[living]),
 };
 const views = {};
 for (const [name, svg] of Object.entries(drawings)) {
  views[name] = `houses/${prefix}-${name}.svg`;
  writeFileSync(join(webDir, views[name]), svg);
 }
 return views;
}

export function checkPick(state, pick) {
 const r = pick.raw === null ? state.base : trial(state, pick.raw);
 assert(r.ok, r.reason);
 for (const k of ['hash', 'a', 'lux', 'flags', 'windows']) assert.deepEqual(r[k], pick[k]);
 assert.equal(r.outside.length, pick.outside);
 return row(r);
}

export function renderHouse(item, jobs, replay, options = {}) {
 const webDir = options.webDir ?? WEB;
 const state = openHouse(item);
 const cache = new Map();
 const output = [];
 for (const job of jobs) {
  const methods = {};
  for (const [name, pick] of Object.entries(job.methods)) {
   if (!cache.has(pick.hash)) {
    if (replay) checkPick(state, pick);
    cache.set(pick.hash, publish(state, pick, `${item.id}-${cache.size}`, webDir));
   }
   const views = cache.get(pick.hash);
   methods[name] = {...pick, views, svg: views.sheet};
  }
  output.push({...job, methods});
 }
 return {id: item.id, count: cache.size, replay, jobs: output};
}

function validateJobs(docs, webDir) {
 const jobs = docs.flatMap(d => d.jobs);
 assert(jobs.length > 0, 'Нет заданий для галереи');
 const ids = new Set(jobs.map(j => j.id));
 assert.equal(ids.size, jobs.length, 'Дублируются идентификаторы заданий');
 for (const j of jobs) {
  for (const key of METHODS) assert(Object.hasOwn(j.methods, key), `Нет метода ${key} в ${j.id}`);
  for (const p of Object.values(j.methods)) {
   for (const file of Object.values(p.views)) assert(existsSync(join(webDir, file)), file);
  }
 }
 return jobs;
}

export function finish(options = {}) {
 const rootDir = options.rootDir ?? ROOT;
 const webDir = options.webDir ?? join(rootDir, 'gallery/');
 const assetsDir = options.assetsDir ?? ASSETS_DEFAULT;
 const gf9CssPath = options.gf9CssPath ?? GF9_CSS_DEFAULT;
 const items = readJson(rootDir, 'test.json');
 assert(Array.isArray(items) && items.length > 0, 'test.json пуст');
 const docs = items.map(({id}) => readJson(rootDir, `panels/${id}.json`));
 const jobs = validateJobs(docs, webDir);
 mkdirSync(webDir, {recursive: true});
 for (const name of ASSETS) {
  copyFileSync(join(assetsDir, name), join(webDir, name));
 }
 const indexHtml = readFileSync(join(assetsDir, 'index.html'), 'utf8');
 if (indexHtml.includes('gf9.css')) {
  copyFileSync(gf9CssPath, join(webDir, 'gf9.css'));
 }
 const {summary} = readJson(rootDir, 'results.json');
 writeFileSync(join(webDir, 'gallery.json'), JSON.stringify({summary, jobs}));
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
 const [part = '0', total = '1'] = process.argv.slice(2);
 if (part === 'finish') finish();
 else {
  mkdirSync(join(WEB, 'houses'), {recursive: true});
  mkdirSync(join(ROOT, 'panels'), {recursive: true});
  const jobs = readJson(ROOT, 'selected.json');
  const groups = Object.groupBy(jobs, j => j.id.split('/')[0]);
  for (const [i, item] of readJson(ROOT, 'test.json').entries()) {
   const file = `panels/${item.id}.json`;
   if (i % +total !== +part || existsSync(join(ROOT, file))) continue;
   const houseJobs = groups[item.id];
   assert(Array.isArray(houseJobs) && houseJobs.length > 0, `Нет заданий для ${item.id}`);
   const d = renderHouse(item, houseJobs, i % 10 === 0);
   saveJson(ROOT, file, d);
   console.log(item.id, d.count, d.replay);
  }
 }
}

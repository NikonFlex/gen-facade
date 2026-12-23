import {readFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {checkGrid} from '../fresh/arch37/catalogue.mjs';
import {findRoom, roundMeters} from '../gf5/geometry.mjs';
import {catalogue, root} from './data.mjs';

const MAX_LIVING = 10;
const INCREMENTS = catalogue('plaster')
 .filter(a => a.scope === 0)
 .map(({dw, up}) => ({dw, up}));

export const sizeKey = o => [Math.round(o.width * 20), Math.round((o.t - o.b) * 20)].join('/');

const emptyBucket = () => ({
 checked: 0,
 over3: 0,
 gridPass: 0,
 sizeErrors: 0,
 axisErrors: 0,
 otherGridErrors: 0,
});

function mergeBucket(target, src) {
 for (const k of Object.keys(target)) target[k] += src[k];
}

function classifyWindows(input) {
 const living = [];
 const other = [];
 input.fixed.forEach((xs, w) => xs.forEach((o, i) => {
  if (o.kind !== 'window') return;
  const entry = {w, i, o, key: sizeKey(o)};
  if (findRoom(input.rooms, input.level, w, o).use === 'living') living.push(entry);
  else other.push(entry);
 }));
 return {living, other};
}

function isStructuralLimit(living, other) {
 const livingSizes = new Set(living.map(x => x.key));
 const otherSizes = new Set(other.map(x => x.key));
 const allSizes = new Set([...livingSizes, ...otherSizes]);
 if (allSizes.size !== 3 || livingSizes.size !== 1 || otherSizes.size !== 2) return false;
 for (const key of otherSizes) if (livingSizes.has(key)) return false;
 const [sample] = living;
 return INCREMENTS.every(({dw, up}) => {
  const next = {
   width: roundMeters(sample.o.width + dw / 100),
   b: sample.o.b,
   t: roundMeters(sample.o.t + up / 100),
  };
  return !allSizes.has(sizeKey(next));
 });
}

function evalFixed(baseFixed, living, mask, inc) {
 const fixed = baseFixed.map(row => row.map(o => ({...o})));
 const sizes = new Set();
 for (let bit = 0; bit < living.length; bit++) {
  if (!(mask & (1 << bit))) continue;
  const {w, i, o} = living[bit];
  const v = fixed[w][i];
  if (inc.dw) v.width = roundMeters(o.width + inc.dw / 100);
  if (inc.up) v.t = roundMeters(o.t + inc.up / 100);
 }
 for (const row of fixed) {
  for (const o of row) if (o.kind === 'window') sizes.add(sizeKey(o));
 }
 const over3 = sizes.size > 3;
 try {
  checkGrid(fixed);
  return {over3, status: 'pass'};
 } catch (err) {
  if (err.constructor !== Error) throw err;
  if (err.message === 'Неверное число типоразмеров') return {over3, status: 'size'};
  if (err.message === 'Несовместимые оси окна') return {over3, status: 'axis'};
  return {over3, status: 'other'};
 }
}

function recordOutcome(bucket, out) {
 bucket.checked++;
 if (out.over3) bucket.over3++;
 if (out.status === 'pass') bucket.gridPass++;
 else if (out.status === 'size') bucket.sizeErrors++;
 else if (out.status === 'axis') bucket.axisErrors++;
 else bucket.otherGridErrors++;
}

export function auditHouse(project) {
 const {fixed} = project.input;
 const {living, other} = classifyWindows(project.input);
 const livingWalls = new Set(living.map(x => x.w)).size;
 const structural = isStructuralLimit(living, other);
 const proper = emptyBucket();
 const full = emptyBucket();
 const skipped = living.length > MAX_LIVING;
 if (!skipped && living.length > 0) {
  const fullMask = (1 << living.length) - 1;
  for (let mask = 1; mask < fullMask; mask++) {
   for (const inc of INCREMENTS) recordOutcome(proper, evalFixed(fixed, living, mask, inc));
  }
  for (const inc of INCREMENTS) recordOutcome(full, evalFixed(fixed, living, fullMask, inc));
 }
 return {livingCount: living.length, livingWalls, structural, skipped, proper, full};
}

export function summarizeSplit(projects) {
 const out = {
  houses: projects.length,
  livingWallsGe2: 0,
  maxLivingWindows: 0,
  skippedOver10: 0,
  structural: 0,
  properSubsets: emptyBucket(),
  fullGroup: emptyBucket(),
 };
 for (const project of projects) {
  const res = auditHouse(project);
  if (res.livingWalls >= 2) out.livingWallsGe2++;
  if (res.livingCount > out.maxLivingWindows) out.maxLivingWindows = res.livingCount;
  if (res.skipped) out.skippedOver10++;
  if (res.structural) out.structural++;
  mergeBucket(out.properSubsets, res.proper);
  mergeBucket(out.fullGroup, res.full);
 }
 return out;
}

function loadSplitProjects(split) {
 const items = JSON.parse(readFileSync(join(root, `${split}.json`), 'utf8'));
 return items.map(({dir}) => JSON.parse(readFileSync(join(dir, 'project.json'), 'utf8')));
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 const report = {
  increments: INCREMENTS,
  train: summarizeSplit(loadSplitProjects('train')),
  test: summarizeSplit(loadSplitProjects('test')),
 };
 console.log(JSON.stringify(report));
}

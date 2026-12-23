import assert from 'node:assert/strict';
import {existsSync, mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {sightPlan, sightlines} from '../fresh/synth/sightlines.mjs';
import {views} from '../fresh/synth/views.mjs';
import {lib} from '../gf88/scan.mjs';

const ROOT = 'outputs/gf11/';
const OUT_DIR = `${ROOT}visibility/`;
const BASE_COUNT = 21;
const DENSE_COUNT = 201;

const readJson = file => JSON.parse(readFileSync(join(ROOT, file), 'utf8'));

function saveJson(file, value) {
 const path = join(ROOT, file);
 assert(!existsSync(path));
 writeFileSync(`${path}.part`, JSON.stringify(value), {flag: 'wx'});
 renameSync(`${path}.part`, path);
}

export function samples(c, count) {
 if (!Number.isInteger(count) || count < 2) {
  throw new RangeError(`count должен быть целым >= 2: ${String(count)}`);
 }
 const [left, front, right] = c.plot.bounds;
 const denom = count - 1;
 return Array.from({length: count}, (_, i) => [left + i * (right - left) / denom, -front, 1.6 - c.base]);
}

export function visibility(h, plan, count = BASE_COUNT) {
 const observers = samples(h.c, count);
 const rays = {};
 for (const level of plan.floors) {
  const {floor, partitions, rooms} = level;
  const sight = {floor, partitions, tolerance: 0.1, goal: 'observe'};
  const scene = {...h, c: {...h.c, sightlines: sight}, metrics: {...h.metrics}};
  scene.metrics.sightlines = sightlines(scene, sightPlan(scene));
  for (const {id, center: [x, y]} of rooms.filter(r => r.use === 'bedroom')) {
   scene.c.viewStudy = {floor, wall: 0, eye: [x, y, 1.55], observers};
   const street = views(scene).street;
   assert.equal(street.unknown, 0, `Неизвестные лучи для ${id} (${count})`);
   rays[id] = street.clear;
  }
 }
 return rays;
}

function reserveEntries(reserve) {
 const list = [];
 for (const split of ['level_main', 'level_repeat']) {
  for (const item of reserve[split] ?? []) list.push({split, item});
 }
 return list;
}

function processHouse(split, item) {
 const doc = readJson(`${split}/${item.id}.json`);
 const rays = {};
 const designIds = [...new Set(doc.groups.design)];
 for (const idx of designIds) {
  const option = doc.options[idx];
  if (!option?.result?.ok) continue;
  const input = {...structuredClone(doc.scene.input), fixed: structuredClone(option.fixed)};
  const h = generate(lib, input);
  const r21 = visibility(h, doc.scene.plan, BASE_COUNT);
  assert.deepEqual(r21, option.result.rays, `Несовпадение 21 луча для ${item.id}/${idx}`);
  rays[idx] = visibility(h, doc.scene.plan, DENSE_COUNT);
 }
 return {id: item.id, rays};
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 const [part = '0', total = '1'] = process.argv.slice(2);
 mkdirSync(OUT_DIR, {recursive: true});
 const entries = reserveEntries(readJson('reserve.json'));
 for (const [i, {split, item}] of entries.entries()) {
  const file = `visibility/${item.id}.json`;
  if (i % +total !== +part || existsSync(join(ROOT, file))) continue;
  const start = Date.now();
  const data = processHouse(split, item);
  saveJson(file, data);
  console.log(item.id, Object.keys(data.rays).length, Date.now() - start);
 }
}

import assert from 'node:assert/strict';
import {readdirSync, readFileSync} from 'node:fs';
import {join} from 'node:path';
import test from 'node:test';
import {available21} from '../tools/hybrid/fresh/synth/core.mjs';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {compile} from '../tools/hybrid/gf861/engine/index.mjs';

const GF37_HOUSES_DIR = '/root/dev/gen-facade-30/tmp/gf37/ready/source/houses';
const GF37_RESULTS_FILE = 'docs/hybrid/gf37/final-results.json';
const readJson = file => JSON.parse(readFileSync(file, 'utf8'));

function loadGf37House(id) {
 const dir = join(GF37_HOUSES_DIR, id);
 const rawProject = readJson(join(dir, 'project.json'));
 const plan = readJson(join(dir, 'plan.json'));
 const card = readJson(join(dir, 'card.json'));
 const originalFixed = rawProject.input.fixed;
 const doors = originalFixed.map(row => row.filter(o => o.kind !== 'window'));
 const project = structuredClone(rawProject);
 project.input.fixed = null;
 return {house: {id, outline: card.outline, project, plan, doors}, card};
}

function nativeFromInput(input) {
 return {
  native: true,
  style: null,
  decor: structuredClone(input.decor),
  finish: input.finish,
  bands: structuredClone(input.bands ?? []),
  roof: {
   type: input.roof,
   form: input.gableForm ?? null,
   rise: input.rise,
   ridgeAt: input.ridgeAt,
   fold: input.fold,
  },
  composition: input.composition,
  rhythm: input.rhythm,
  order: input.order,
  ops: [],
 };
}

test('воспроизведение всех 93 кодов GF37 на 48 домах gf37/ready без потерь', () => {
 const results = readJson(GF37_RESULTS_FILE);
 const expected93 = new Set([
  ...Object.keys(results.parts.train.details),
  ...Object.keys(results.parts.val.details),
 ].map(Number));
 assert.equal(expected93.size, 93);
 for (const id of expected93) {
  assert.ok(available21.includes(id), `Код ${id} отсутствует в available21`);
 }

 const houseIds = readdirSync(GF37_HOUSES_DIR).sort();
 assert.equal(houseIds.length, 48);

 const seenApplied = new Set();
 const failures = [];
 for (const id of houseIds) {
  const {house, card} = loadGf37House(id);
  const res = compile(lib, house, nativeFromInput(house.project.input));
  if (!res.ok) {
   failures.push(`${id}: ${res.reason} [${res.diagnostics.map(d => d.code).join(',')}]`);
   continue;
  }
  assert.ok(res.calls <= 2, `${id}: calls=${res.calls}`);
  for (const code of res.applied) seenApplied.add(code);
  for (const code of card.applied) {
   if (!res.applied.includes(code)) {
    failures.push(`${id}: потерян код карточки ${code}`);
   }
  }
 }

 assert.deepEqual(failures, [], `Ошибки воспроизведения gf37:\n${failures.join('\n')}`);
 const missing = [...expected93].filter(id => !seenApplied.has(id)).sort((a, b) => a - b);
 assert.deepEqual(missing, [], `Не воспроизведены коды GF37: ${missing.join(',')}`);
});

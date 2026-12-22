import assert from 'node:assert/strict';
import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {catalog21} from '../fresh/synth/registry21.mjs';
import {profiles21} from '../fresh/synth/styles21.mjs';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_ROWS_DIR = 'outputs/gf8/rows';
const DEFAULT_OUT_DIR = 'outputs/gf8/replacement';

export const FAMILY_GROUP = {
 roof: 'roof',
 casing: 'trim',
 canopy: 'porch',
 deck: 'deck',
};

const CATALOG_GROUPS = new Map(catalog21.map(([id, group]) => [id, group]));

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

function assertNumericIds(ids, label) {
 if (!Array.isArray(ids)) throw new TypeError(`${label} должен быть массивом`);
 for (const id of ids) {
  if (!Number.isInteger(id)) throw new TypeError(`${label} содержит нечисловой id: ${String(id)}`);
 }
}

export function styleProfileIds(style) {
 const profile = profiles21.find(p => p.id === style);
 if (!profile) throw new TypeError(`Не найден профиль стиля: ${String(style)}`);
 assertNumericIds(profile.items, 'profiles21.items');
 return profile.items;
}

export function classifyReplacement({
 family,
 baseApplied,
 nextApplied,
 requiredIds,
 styleIds,
 groupById = CATALOG_GROUPS,
}) {
 const expectedGroup = FAMILY_GROUP[family];
 if (!expectedGroup) throw new TypeError(`Неподдерживаемое семейство: ${String(family)}`);
 assertNumericIds(baseApplied, 'baseApplied');
 assertNumericIds(nextApplied, 'nextApplied');
 assertNumericIds(requiredIds, 'requiredIds');
 assertNumericIds(styleIds, 'styleIds');

 const nextSet = new Set(nextApplied);
 const requiredSet = new Set(requiredIds);
 const styleSet = new Set(styleIds);
 const lost = baseApplied.filter(id => !nextSet.has(id));
 const lostGroups = [...new Set(lost.map(id => groupById.get(id) ?? 'unknown'))];
 const sameFamilyOnly =
  lost.length > 0 &&
  lost.every(
   id =>
    groupById.get(id) === expectedGroup &&
    !requiredSet.has(id) &&
    !styleSet.has(id),
  );
 return {lost, lostGroups, sameFamilyOnly};
}

export function analyzeHouse(houseId, deps, outPath) {
 const {
  ctx,
  rowsData,
  actions,
  groupById = CATALOG_GROUPS,
  styleIds,
  applyAction,
  evaluate,
  corpusInspect,
  computeMaterialized,
 } = deps;
 assert.equal(rowsData.base?.hash, ctx.base.hash, `Несовпадение base.hash для ${houseId}`);

 const actionById = new Map(actions.map(a => [a.id, a]));
 const requiredIds = ctx.project.input.decor?.required ?? [];
 assertNumericIds(requiredIds, 'input.decor.required');

 const candidates = (rowsData.rows ?? []).filter(
  r => r && r.ok === false && r.reason === 'applied' && Object.hasOwn(FAMILY_GROUP, r.family),
 );

 const rows = [];
 for (const item of candidates) {
  const action = actionById.get(item.id);
  if (!action) throw new TypeError(`Не найдено действие: ${String(item.id)}`);
  const nextProject = applyAction(structuredClone(ctx.project), action);
  const evalRes = evaluate(ctx, nextProject, [item.family]);
  assert.equal(evalRes.ok, false, `Ожидался отказ для ${houseId}/${item.id}`);
  assert.equal(evalRes.reason, 'applied', `Ожидалась причина 'applied' для ${houseId}/${item.id}`);

  const {row, observed} = corpusInspect(
   ctx.lib,
   nextProject,
   ctx.house.card.style,
   ctx.house.card.id,
  );
  const mat = computeMaterialized(observed);
  const cls = classifyReplacement({
   family: item.family,
   baseApplied: ctx.base.signals.applied,
   nextApplied: row.applied,
   requiredIds,
   styleIds,
   groupById,
  });
  rows.push({
   id: item.id,
   family: item.family,
   lost: cls.lost,
   lostGroups: cls.lostGroups,
   sameFamilyOnly: cls.sameFamilyOnly,
   changed: mat.hash !== ctx.base.hash,
   hash: mat.hash,
  });
 }

 const payload = {id: houseId, rows};
 writeJsonAtomic(outPath, payload);
 return payload;
}

function defaultHouseIds() {
 return Array.from({length: 48}, (_, i) => `h${String(i + 1).padStart(2, '0')}`);
}

async function runCli() {
 const args = process.argv.slice(2).filter(a => !a.startsWith('--'));
 const houseIds = args.length ? args : defaultHouseIds();
 const {load} = await import('../fresh/world33/cases.mjs');
 const {inspect: corpusInspect} = await import('../fresh/corpus33/candidate.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../gf5/measure.mjs');
 const {ACTIONS, applyAction} = await import('./actions.mjs');
 const {computeMaterialized, createContext, evaluate} = await import('./engine.mjs');

 const {lib} = load(DEFAULT_SITE);
 const housesDir = resolve(process.cwd(), DEFAULT_HOUSES_DIR);
 const rowsDir = resolve(process.cwd(), DEFAULT_ROWS_DIR);
 const outDir = resolve(process.cwd(), DEFAULT_OUT_DIR);

 let totalRows = 0;
 let sameFamTotal = 0;
 for (const id of houseIds) {
  const rowsData = JSON.parse(readFileSync(join(rowsDir, `${id}.json`), 'utf8'));
  const house = loadHouse({id, dir: join(housesDir, id)});
  const ctx = createContext(lib, house);
  const styleIds = styleProfileIds(house.card.style);
  const res = analyzeHouse(
   id,
   {ctx, rowsData, actions: ACTIONS, styleIds, applyAction, evaluate, corpusInspect, computeMaterialized},
   join(outDir, `${id}.json`),
  );
  const sameFam = res.rows.filter(r => r.sameFamilyOnly && r.changed).length;
  totalRows += res.rows.length;
  sameFamTotal += sameFam;
  process.stdout.write(`${id}: sameFamilyOnly=${sameFam}/${res.rows.length}\n`);
 }
 process.stdout.write(`TOTAL: sameFamilyOnly=${sameFamTotal}/${totalRows}\n`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

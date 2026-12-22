import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual as same} from 'node:util';
import {isRefusalError} from '../../gf6/engine.mjs';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_LINKED_ROWS_DIR = 'outputs/gf8-linked/rows';
const DEFAULT_OUT_DIR = 'outputs/gf8-linked/belt';
const ALLOWED_CHANGED_INPUT = new Set(['secondary', 'finish', 'bands']);
const EPS = 1e-6;

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

function round6(x) {
 return Math.round(x * 1e6) / 1e6;
}

const close = (a, b) => Math.abs(Number(a) - Number(b)) <= EPS;

function subtractRect(zone, strip) {
 if (zone.wall !== strip.wall) return [zone];
 if (strip.to <= zone.from + EPS || strip.from >= zone.to - EPS) return [zone];
 if (strip.top <= zone.bottom + EPS || strip.bottom >= zone.top - EPS) return [zone];
 const pieces = [];
 const ixFrom = Math.max(zone.from, strip.from);
 const ixTo = Math.min(zone.to, strip.to);
 if (ixFrom > zone.from + EPS) {
  pieces.push({...zone, to: ixFrom});
 }
 if (ixTo < zone.to - EPS) {
  pieces.push({...zone, from: ixTo});
 }
 if (strip.bottom > zone.bottom + EPS) {
  pieces.push({...zone, from: ixFrom, to: ixTo, top: Math.min(zone.top, strip.bottom)});
 }
 if (strip.top < zone.top - EPS) {
  pieces.push({...zone, from: ixFrom, to: ixTo, bottom: Math.max(zone.bottom, strip.top)});
 }
 return pieces;
}

export function buildBeltBands(baseZones, woodStrips) {
 let current = baseZones.map(z => ({
  wall: z.wall,
  from: z.from,
  to: z.to,
  bottom: z.bottom,
  top: z.top,
  role: z.role,
  material: z.material,
 }));
 for (const strip of woodStrips) {
  const next = [];
  for (const z of current) {
   next.push(...subtractRect(z, strip));
  }
  current = next;
 }
 return current.filter(z => z.to - z.from > EPS && z.top - z.bottom > EPS);
}

function checkChangedFieldsOnly(baseProject, candidate) {
 for (const key of new Set([...Object.keys(baseProject), ...Object.keys(candidate)])) {
  if (key === 'input') continue;
  if (!same(baseProject[key], candidate[key])) return `Изменено запрещённое поле ${key}`;
 }
 const bi = baseProject.input ?? {};
 const ci = candidate.input ?? {};
 for (const key of new Set([...Object.keys(bi), ...Object.keys(ci)])) {
  if (same(bi[key], ci[key])) continue;
  if (!ALLOWED_CHANGED_INPUT.has(key)) return `Изменено запрещённое поле input.${key}`;
 }
 return null;
}

function failPayload(id, reason, baseBeltArea = 0) {
 return {
  id,
  ok: false,
  reason,
  project: null,
  signals: null,
  hash: '',
  baseBeltArea: round6(baseBeltArea),
  keptBeltArea: 0,
  woodArea: 0,
 };
}

function verifySingleWoodEntry(h) {
 const entries = h.walls.flatMap((w, wall) =>
  w.openings
   .filter(o => o.kind === 'entry')
   .map(o => ({wall, u: o.u, width: o.width, b: o.b, t: o.t})),
 );
 if (entries.length !== 1) {
  return {met: false, reason: 'Нет единственной входной двери', woodArea: 0, zones: []};
 }
 const door = entries[0];
 const zones = (h.metrics?.finishes?.zones ?? []).filter(
  z => z.role === 'accent' && z.material === 'wood' && z.wall === door.wall && Number(z.exposed) > 0,
 );
 const covering = zones.find(
  z =>
   z.from <= door.u - door.width / 2 + EPS &&
   z.to >= door.u + door.width / 2 - EPS &&
   z.bottom <= door.b + EPS &&
   z.top >= door.t - EPS,
 );
 const wallInfo = (h.metrics?.finishes?.walls ?? []).find(w => w.wall === door.wall);
 const mainLeft = Number(wallInfo?.visible?.main ?? 0);
 const exposedMain = Number(h.metrics?.finishes?.exposedMain ?? 0);
 const woodArea = zones.reduce((s, z) => s + Number(z.exposed), 0);
 let reason = '';
 if (h.c.finish !== 'entry' || h.c.secondary !== 'wood') {
  reason = 'Сброшена отделка дерева у входа';
 } else if (!covering) {
  reason = 'Потерян деревянный акцент у входа после сборки';
 } else if (mainLeft <= EPS) {
  reason = 'На входной стене нет открытого основного покрытия';
 } else if (exposedMain <= EPS) {
  reason = 'На доме нет открытого основного покрытия';
 }
 return {met: reason === '', reason, woodArea, zones};
}

function verifyKeptBands(bands, baseZones, candZones, entryWall) {
 const baseColorsByWall = new Map();
 const baseExposedByWall = new Map();
 for (const z of baseZones) {
  if (z.color) {
   const set = baseColorsByWall.get(z.wall) ?? new Set();
   set.add(z.color);
   baseColorsByWall.set(z.wall, set);
  }
  baseExposedByWall.set(z.wall, (baseExposedByWall.get(z.wall) ?? 0) + Number(z.exposed ?? 0));
 }

 const matched = [];
 for (const band of bands) {
  const found = candZones.find(
   z =>
    z.wall === band.wall &&
    z.role === band.role &&
    z.material === band.material &&
    close(z.from, band.from) &&
    close(z.to, band.to) &&
    close(z.bottom, band.bottom) &&
    close(z.top, band.top),
  );
  if (!found) {
   return {ok: false, reason: `Потеряна полоса пояса на стене ${band.wall} [${band.from}, ${band.to}]`, keptBeltArea: 0};
  }
  const wallColors = baseColorsByWall.get(band.wall);
  if (wallColors?.size && (!found.color || !wallColors.has(found.color))) {
   return {ok: false, reason: `Изменён или потерян цвет пояса на стене ${band.wall}`, keptBeltArea: 0};
  }
  matched.push(found);
 }

 const keptByWall = new Map();
 for (const z of matched) {
  keptByWall.set(z.wall, (keptByWall.get(z.wall) ?? 0) + Number(z.exposed ?? 0));
 }
 for (const [wall, baseArea] of baseExposedByWall.entries()) {
  if (wall === entryWall) continue;
  const keptArea = keptByWall.get(wall) ?? 0;
  if (keptArea < baseArea - EPS) {
   return {ok: false, reason: `Уменьшилась площадь пояса вне входной стены ${wall}`, keptBeltArea: 0};
  }
 }
 const keptBeltArea = matched.reduce((s, z) => s + Number(z.exposed ?? 0), 0);
 if (keptBeltArea <= EPS) {
  return {ok: false, reason: 'Пояс первого этажа не сохранился после сборки', keptBeltArea: 0};
 }
 return {ok: true, reason: '', keptBeltArea};
}

export function repairBeltHouse(houseId, deps) {
 const {ctx, linkedRow, options, evaluate, corpusInspect, check31} = deps;
 if (linkedRow.id !== houseId || linkedRow.base?.hash !== ctx.base.hash) {
  throw new Error(`${houseId}: несовпадение id или base.hash`);
 }
 if (ctx.project.input?.finish !== 'base') {
  return {id: houseId, skipped: true};
 }
 if (Array.isArray(ctx.project.input.bands) && ctx.project.input.bands.length > 0) {
  return failPayload(houseId, 'Исходник уже содержит input.bands');
 }

 const woodJob = (linkedRow.jobs ?? []).find(j => j.target === 'wood');
 if (!woodJob || woodJob.winner === null) {
  return failPayload(houseId, 'Нет успешного варианта wood в GF8-linked');
 }
 const optList = options(structuredClone(ctx.project), 'wood');
 const expected = optList[woodJob.winner];
 const winTrial = woodJob.trials?.[woodJob.winner];
 if (!expected || !same(woodJob.project, expected.project)) {
  throw new Error(`${houseId}/wood: победитель не совпадает с options[${woodJob.winner}]`);
 }
 if (!winTrial || winTrial.ok !== true || winTrial.met !== true || winTrial.name !== expected.name) {
  throw new Error(`${houseId}/wood: некорректные метаданные победителя`);
 }

 const baseH = corpusInspect(ctx.lib, ctx.project, ctx.house.card.style, ctx.house.card.id).observed.geometry;
 const woodH = corpusInspect(ctx.lib, woodJob.project, ctx.house.card.style, ctx.house.card.id).observed.geometry;
 const baseZones = (baseH.metrics?.finishes?.zones ?? []).filter(z => z.role === 'accent');
 const baseBeltArea = baseZones.reduce((s, z) => s + Number(z.exposed ?? 0), 0);
 if (!baseZones.length || baseBeltArea <= 0) {
  return failPayload(houseId, 'Нет видимого пояса в исходнике', baseBeltArea);
 }

 const woodCheck = verifySingleWoodEntry(woodH);
 if (!woodCheck.met) {
  return failPayload(houseId, 'Нет корректной деревянной полосы входа', baseBeltArea);
 }
 const bands = buildBeltBands(baseZones, woodCheck.zones);
 if (!bands.length) {
  return failPayload(houseId, 'После вычитания полосы входа пояс пуст', baseBeltArea);
 }

 const candidate = structuredClone(woodJob.project);
 candidate.input.bands = bands;
 const fieldErr = checkChangedFieldsOnly(ctx.project, candidate);
 if (fieldErr) return failPayload(houseId, fieldErr, baseBeltArea);

 const ev = evaluate(ctx, structuredClone(candidate), ['secondary', 'finish']);
 if (!ev || !ev.ok) return failPayload(houseId, ev?.reason || 'отказ проверки', baseBeltArea);
 if (!ev.changed) return failPayload(houseId, 'Комбинация с поясом не изменила проект', baseBeltArea);
 if (!ev.hash || ev.hash === ctx.base.hash || ev.hash === winTrial.hash) {
  return failPayload(houseId, 'Хеш совпадает с исходником или обычным wood', baseBeltArea);
 }
 const candH = corpusInspect(ctx.lib, candidate, ctx.house.card.style, ctx.house.card.id).observed.geometry;
 try {
  check31(candH, baseH);
 } catch (err) {
  if (!isRefusalError(err)) throw err;
  return failPayload(houseId, err.message, baseBeltArea);
 }

 const candWood = verifySingleWoodEntry(candH);
 if (!candWood.met || candWood.woodArea <= EPS) {
  return failPayload(houseId, candWood.reason || 'Потерян деревянный акцент у входа после сборки', baseBeltArea);
 }
 const entryWall = woodCheck.zones[0].wall;
 const bandCheck = verifyKeptBands(
  bands,
  baseZones,
  candH.metrics?.finishes?.zones ?? [],
  entryWall,
 );
 if (!bandCheck.ok) {
  return failPayload(houseId, bandCheck.reason, baseBeltArea);
 }

 return {
  id: houseId,
  ok: true,
  reason: '',
  project: candidate,
  signals: ev.signals,
  hash: ev.hash,
  baseBeltArea: round6(baseBeltArea),
  keptBeltArea: round6(bandCheck.keptBeltArea),
  woodArea: round6(candWood.woodArea),
 };
}

function defaultHouseIds() {
 return Array.from({length: 48}, (_, i) => `h${String(i + 1).padStart(2, '0')}`);
}

async function runCli() {
 const args = process.argv.slice(2).filter(a => !a.startsWith('--'));
 const houseIds = args.length ? args : defaultHouseIds();
 const {inspect: corpusInspect} = await import('../../fresh/corpus33/candidate.mjs');
 const {check31} = await import('../../fresh/synth/check31.mjs');
 const {load} = await import('../../fresh/world33/cases.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../../gf5/measure.mjs');
 const {createContext, evaluate} = await import('../engine.mjs');
 const {options} = await import('./options.mjs');

 const {lib} = load(DEFAULT_SITE);
 const housesDir = resolve(process.cwd(), DEFAULT_HOUSES_DIR);
 const linkedDir = resolve(process.cwd(), DEFAULT_LINKED_ROWS_DIR);
 const outDir = resolve(process.cwd(), DEFAULT_OUT_DIR);
 for (const id of houseIds) {
  const linkedRow = JSON.parse(readFileSync(join(linkedDir, `${id}.json`), 'utf8'));
  const house = loadHouse({id, dir: join(housesDir, id)});
  const ctx = createContext(lib, house);
  const res = repairBeltHouse(id, {
   ctx,
   linkedRow,
   options,
   evaluate,
   corpusInspect,
   check31,
  });
  if (res.skipped) {
   process.stdout.write(`${id}: skip (finish=${ctx.project.input?.finish})\n`);
   continue;
  }
  writeJsonAtomic(join(outDir, `${id}.json`), res);
  process.stdout.write(
   `${id}: ok=${res.ok} kept=${res.keptBeltArea}/${res.baseBeltArea} wood=${res.woodArea}${res.reason ? ` (${res.reason})` : ''}\n`,
  );
 }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

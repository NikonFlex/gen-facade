import assert from 'node:assert/strict';
import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_LINKED_ROWS_DIR = 'outputs/gf8-linked/rows';
const DEFAULT_OUT_DIR = 'outputs/gf8-linked/drain';
const ROOF_TARGETS = new Set(['flat', 'shed', 'hip', 'gable']);

const close = (a, b) => Math.abs(a - b) < 1e-6;

// Copied verbatim from fresh/synth/outlets31.mjs because lowEdge is not exported.
function lowEdge(h, w, roofAtFn) {
 const block = w.block ? h.blocks.find(b => b.id === w.block) : h;
 const [x, y] = w.start;
 const dx = w.end[0] - x;
 const dy = w.end[1] - y;
 const a = x + dx / 2;
 const b = y + dy / 2;
 const step = 0.02 / w.length;
 const height = (px, py) => roofAtFn(block === h ? h : block.planes, px, py);
 const edge = height(a, b);
 return w.top.every(([, z]) => close(z, edge)) && height(a - dy * step, b + dx * step) > edge;
}

function writeJsonAtomic(filePath, payload) {
 mkdirSync(dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 renameSync(tmp, filePath);
}

export function inspectDrain(h, {outletsFn, roofAtFn}) {
 const lowWalls = h.walls.filter(w => lowEdge(h, w, roofAtFn)).map(w => w.index + 1);
 const lowSet = new Set(lowWalls);
 const foundOutlets = outletsFn(h);
 for (const o of foundOutlets) {
  assert.ok(
   lowSet.has(o.wall),
   `Выпуск на стене ${o.wall}, не распознанной как нижняя кромка [${lowWalls.join(',')}]`,
  );
 }
 const drainedSet = new Set(foundOutlets.map(o => o.wall));
 const drainedWalls = lowWalls.filter(wall => drainedSet.has(wall));
 const missingWalls = lowWalls.filter(wall => !drainedSet.has(wall));
 const covered = lowWalls.length > 0 && missingWalls.length === 0;
 return {lowWalls, drainedWalls, missingWalls, outlets: foundOutlets, covered};
}

export function diagnoseHouse(houseId, deps, outPath) {
 const {ctx, linkedRow, options, inspectOption, corpusInspect, outletsFn, roofAtFn} = deps;
 assert.equal(linkedRow.base?.hash, ctx.base.hash, `Несовпадение base.hash для ${houseId}`);

 const rows = [];
 for (const job of linkedRow.jobs ?? []) {
  if (!ROOF_TARGETS.has(job.target) || job.winner !== null) continue;
  const idx = (job.trials ?? []).findIndex(t => t && t.ok === false && t.reason === 'outlets');
  if (idx < 0) continue;

  const list = options(structuredClone(ctx.project), job.target);
  assert.ok(idx < list.length, `Нет варианта ${job.target}[${idx}] для ${houseId}`);
  const candidate = list[idx].project;

  const checked = inspectOption(ctx, structuredClone(candidate), job.target);
  assert.equal(checked.ok, false, `Ожидался отказ для ${houseId}/${job.target}[${idx}]`);
  assert.equal(checked.reason, 'outlets', `Ожидалась причина 'outlets' для ${houseId}/${job.target}[${idx}]`);

  const baseH = corpusInspect(ctx.lib, ctx.project, ctx.house.card.style, ctx.house.card.id).observed.geometry;
  const nextH = corpusInspect(ctx.lib, candidate, ctx.house.card.style, ctx.house.card.id).observed.geometry;
  const before = inspectDrain(baseH, {outletsFn, roofAtFn});
  const after = inspectDrain(nextH, {outletsFn, roofAtFn});
  rows.push({target: job.target, index: idx, before, after});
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
 const {load} = await import('../../fresh/world33/cases.mjs');
 const {inspect: corpusInspect} = await import('../../fresh/corpus33/candidate.mjs');
 const {roofAt} = await import('../../fresh/synth/core.mjs');
 const {outlets} = await import('../../fresh/synth/outlets31.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../../gf5/measure.mjs');
 const {createContext} = await import('../engine.mjs');
 const {inspectOption} = await import('./check.mjs');
 const {options} = await import('./options.mjs');

 const {lib} = load(DEFAULT_SITE);
 const housesDir = resolve(process.cwd(), DEFAULT_HOUSES_DIR);
 const linkedDir = resolve(process.cwd(), DEFAULT_LINKED_ROWS_DIR);
 const outDir = resolve(process.cwd(), DEFAULT_OUT_DIR);

 let total = 0;
 let zeroAfter = 0;
 let coveredAfter = 0;
 for (const id of houseIds) {
  const linkedRow = JSON.parse(readFileSync(join(linkedDir, `${id}.json`), 'utf8'));
  const house = loadHouse({id, dir: join(housesDir, id)});
  const ctx = createContext(lib, house);
  const res = diagnoseHouse(
   id,
   {ctx, linkedRow, options, inspectOption, corpusInspect, outletsFn: outlets, roofAtFn: roofAt},
   join(outDir, `${id}.json`),
  );
  total += res.rows.length;
  zeroAfter += res.rows.filter(r => r.after.outlets.length === 0).length;
  coveredAfter += res.rows.filter(r => r.after.covered).length;
  process.stdout.write(`${id}: rows=${res.rows.length}\n`);
 }
 process.stdout.write(`TOTAL: rows=${total}, zeroAfter=${zeroAfter}, coveredAfter=${coveredAfter}\n`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

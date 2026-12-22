import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const DEFAULT_ROWS_DIR = 'outputs/gf8/rows';
const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_OUT_PATH = 'outputs/gf8/pixels.json';
const DEFAULT_PYTHON = '/root/dev/gen-facade/.venv/bin/python3';
const DEFAULT_WIDTH = 512;
const DEFAULT_HEIGHT = 1024;
const RGB_THRESHOLD = 8;

const COMPARE_PY = `
import base64, io, json, sys
import numpy as np
from PIL import Image

payload = json.load(sys.stdin)
a = np.asarray(Image.open(io.BytesIO(base64.b64decode(payload["a"]))).convert("RGB"), dtype=np.int16)
b = np.asarray(Image.open(io.BytesIO(base64.b64decode(payload["b"]))).convert("RGB"), dtype=np.int16)
if a.shape != b.shape:
    raise ValueError(f"Image shape mismatch: {a.shape} != {b.shape}")
diff = np.abs(a - b).max(axis=2) >= int(payload["threshold"])
changed = int(diff.sum())
total = int(diff.size)
print(json.dumps({"changedPixels": changed, "fraction": changed / total if total else 0.0}))
`;

export function normalizeSvg(svg) {
 return svg
  .replace(/<!--[\s\S]*?-->/g, '')
  .replace(/<(title|desc|metadata)\b[\s\S]*?<\/\1>/gi, '');
}

export function svgSha256(svg) {
 return createHash('sha256').update(normalizeSvg(svg)).digest('hex');
}

export function pickFirstChanged(docs, actionIds) {
 const sorted = [...docs].sort((a, b) => a.id.localeCompare(b.id));
 const wanted = new Set(actionIds);
 const picked = new Map();
 for (const doc of sorted) {
  for (const row of doc.rows) {
   if (!wanted.has(row.id) || picked.has(row.id)) continue;
   if (row.ok && row.changed) picked.set(row.id, {house: doc.id, doc, row});
  }
 }
 return picked;
}

function rasterizeSvgPng(svg, width, height) {
 return execFileSync(
  'rsvg-convert',
  ['-w', String(width), '-h', String(height), '-b', 'white', '-f', 'png'],
  {input: Buffer.from(svg, 'utf8'), maxBuffer: 64 * 1024 * 1024},
 );
}

export function compareSvgsPixels(
 baseSvg,
 nextSvg,
 width = DEFAULT_WIDTH,
 height = DEFAULT_HEIGHT,
 pythonBin = DEFAULT_PYTHON,
) {
 const pngA = rasterizeSvgPng(baseSvg, width, height);
 const pngB = rasterizeSvgPng(nextSvg, width, height);
 const stdin = JSON.stringify({
  a: pngA.toString('base64'),
  b: pngB.toString('base64'),
  threshold: RGB_THRESHOLD,
 });
 const stdout = execFileSync(pythonBin, ['-c', COMPARE_PY], {
  input: stdin,
  encoding: 'utf8',
  maxBuffer: 4 * 1024 * 1024,
 });
 const parsed = JSON.parse(stdout);
 if (!Number.isInteger(parsed.changedPixels) || !Number.isFinite(parsed.fraction)) {
  throw new Error(`Invalid pixel diff output: ${stdout}`);
 }
 return parsed;
}

function writeJsonAtomic(filePath, payload) {
 fs.mkdirSync(path.dirname(filePath), {recursive: true});
 const tmp = `${filePath}.${process.pid}.tmp`;
 fs.writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
 fs.renameSync(tmp, filePath);
}

function parseCliArgs(argv) {
 const opts = {
  rowsDir: DEFAULT_ROWS_DIR,
  housesDir: DEFAULT_HOUSES_DIR,
  outPath: DEFAULT_OUT_PATH,
  width: DEFAULT_WIDTH,
  height: DEFAULT_HEIGHT,
 };
 for (let i = 0; i < argv.length; i++) {
  const arg = argv[i];
  if (arg === '--rows' && i + 1 < argv.length) opts.rowsDir = argv[++i];
  else if (arg === '--houses' && i + 1 < argv.length) opts.housesDir = argv[++i];
  else if (arg === '--out' && i + 1 < argv.length) opts.outPath = argv[++i];
  else if (arg === '--width' && i + 1 < argv.length) opts.width = Number(argv[++i]);
  else if (arg === '--height' && i + 1 < argv.length) opts.height = Number(argv[++i]);
 }
 return opts;
}

async function runCli() {
 const opts = parseCliArgs(process.argv.slice(2));
 const rowsDir = path.resolve(process.cwd(), opts.rowsDir);
 const housesDir = path.resolve(process.cwd(), opts.housesDir);
 const outPath = path.resolve(process.cwd(), opts.outPath);

 const {generate, sheet} = await import('../fresh/synth/core.mjs');
 const {load} = await import('../fresh/world33/cases.mjs');
 const {DEFAULT_SITE, loadHouse} = await import('../gf5/measure.mjs');
 const {ACTIONS, applyAction} = await import('./actions.mjs');

 const files = fs.readdirSync(rowsDir).filter(f => f.endsWith('.json')).sort();
 if (!files.length) throw new Error(`No row JSON files in ${rowsDir}`);
 const docs = files.map(f => JSON.parse(fs.readFileSync(path.join(rowsDir, f), 'utf8')));
 const actionMap = new Map(ACTIONS.map(a => [a.id, a]));
 const picked = pickFirstChanged(docs, actionMap.keys());
 const {lib} = load(DEFAULT_SITE);
 const baseSvgCache = new Map();
 const rows = [];

 for (const action of ACTIONS) {
  const hit = picked.get(action.id);
  if (!hit) continue;
  const {house: houseId, doc, row} = hit;
  if (action.family === 'garden') {
   const baseGarden = doc.base?.signals?.gardenHash ?? null;
   const nextGarden = row.signals?.gardenHash ?? null;
   rows.push({
    id: action.id,
    family: action.family,
    house: houseId,
    changedPixels: null,
    fraction: null,
    gardenChanged: baseGarden !== nextGarden,
    svgChanged: null,
   });
   continue;
  }

  const house = loadHouse({id: houseId, dir: path.join(housesDir, houseId)});
  let baseSvg = baseSvgCache.get(houseId);
  if (!baseSvg) {
   baseSvg = sheet(generate(lib, structuredClone(house.project.input)));
   const gotBase = svgSha256(baseSvg);
   if (gotBase !== doc.base.signals.svgHash) {
    throw new Error(`${houseId} base svgHash mismatch: ${gotBase} != ${doc.base.signals.svgHash}`);
   }
   baseSvgCache.set(houseId, baseSvg);
  }

  const nextProject = applyAction(house.project, action);
  const nextSvg = sheet(generate(lib, structuredClone(nextProject.input)));
  const gotNext = svgSha256(nextSvg);
  if (gotNext !== row.signals.svgHash) {
   throw new Error(`${houseId}/${action.id} svgHash mismatch: ${gotNext} != ${row.signals.svgHash}`);
  }
  const diff = compareSvgsPixels(baseSvg, nextSvg, opts.width, opts.height);
  rows.push({
   id: action.id,
   family: action.family,
   house: houseId,
   changedPixels: diff.changedPixels,
   fraction: diff.fraction,
   svgChanged: doc.base.signals.svgHash !== row.signals.svgHash,
  });
  process.stdout.write(`${action.id} (${houseId}): ${diff.changedPixels} px (${(diff.fraction * 100).toFixed(2)}%)\n`);
 }

 const payload = {
  width: opts.width,
  height: opts.height,
  threshold: RGB_THRESHOLD,
  rows,
 };
 writeJsonAtomic(outPath, payload);
 process.stdout.write(`Wrote ${rows.length} rows to ${outPath}\n`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
 runCli().catch(err => {
  process.stderr.write(`${err?.stack ?? err}\n`);
  process.exit(1);
 });
}

import {mkdirSync, readFileSync, renameSync, writeFileSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {performance} from 'node:perf_hooks';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {load} from '../fresh/world33/cases.mjs';
import {measureHouse} from './inspect.mjs';

export const DEFAULT_SITE = '/root/dev/gen-facade-30/tmp/gf31/site';
const ACTIONS_PATH = join(dirname(fileURLToPath(import.meta.url)), 'actions.json');

const readJson = path => JSON.parse(readFileSync(path, 'utf8'));

export function parseShard(spec = '0/1') {
 const parts = String(spec).split('/');
 if (parts.length !== 2) throw new TypeError(`Неверный шард: ${spec}`);
 const [index, total] = parts.map(Number);
 if (!Number.isInteger(index) || !Number.isInteger(total) || total < 1 || index < 0 || index >= total) {
  throw new TypeError(`Неверный шард: ${spec}`);
 }
 return {index, total};
}

export function loadHouse(entry) {
 const take = name => readJson(join(entry.dir, `${name}.json`));
 return {id: entry.id, project: take('project'), plan: take('plan'), card: take('card'), audit: take('audit')};
}

function writeAtomic(path, data) {
 const tmp = `${path}.${process.pid}.tmp`;
 writeFileSync(tmp, `${JSON.stringify(data)}\n`);
 renameSync(tmp, path);
}

export function runShard(indexPath, outDir, shardSpec = '0/1', options = {}) {
 const {index, total} = parseShard(shardSpec);
 const entries = readJson(indexPath);
 if (!Array.isArray(entries)) throw new TypeError('index.json должен быть массивом');
 const actions = options.actions ?? readJson(ACTIONS_PATH);
 const lib = options.lib ?? load(options.site ?? DEFAULT_SITE).lib;
 mkdirSync(outDir, {recursive: true});
 const written = [];
 for (const [j, entry] of entries.entries()) {
  if (j % total !== index) continue;
  const t0 = performance.now();
  const row = measureHouse(lib, loadHouse(entry), actions);
  const outPath = join(outDir, `${entry.id}.json`);
  writeAtomic(outPath, row);
  const ok = row.trials.filter(t => t.ok).length;
  const ms = Math.round(performance.now() - t0);
  if (!options.quiet) console.log(`${entry.id} ok=${ok}/${row.trials.length} ${ms}ms`);
  written.push({id: entry.id, path: outPath, ok, total: row.trials.length, ms});
 }
 return written;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
 const [indexPath, outDir, shard = '0/1'] = process.argv.slice(2);
 if (!indexPath || !outDir) {
  console.error('Usage: node tools/hybrid/gf5/measure.mjs <index.json> <outDir> [i/n]');
  process.exit(2);
 }
 runShard(indexPath, outDir, shard);
}

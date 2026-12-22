import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_OUT_DIR = 'outputs/gf8/rows';

export class InapplicableError extends Error {
  constructor(message) {
    super(message);
    this.name = 'InapplicableError';
  }
}

function writeJsonAtomic(filePath, payload) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, `${JSON.stringify(payload)}\n`, 'utf8');
  fs.renameSync(tmp, filePath);
}

function stableJson(value) {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(stableJson).join(',')}]`;
  const keys = Object.keys(value).sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${stableJson(value[k])}`).join(',')}}`;
}

function sameIds(a, b) {
  return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((v, i) => v === b[i]);
}

function sanitizeResult(action, raw, baseHash) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new TypeError(`evaluate(${action.id}) must return an object`);
  }
  if (typeof raw.ok !== 'boolean') {
    throw new TypeError(`evaluate(${action.id}).ok must be boolean`);
  }
  if (typeof raw.changed !== 'boolean') {
    throw new TypeError(`evaluate(${action.id}).changed must be boolean`);
  }
  if (raw.reason !== undefined && typeof raw.reason !== 'string') {
    throw new TypeError(`evaluate(${action.id}).reason must be string`);
  }
  if (typeof raw.hash !== 'string') {
    throw new TypeError(`evaluate(${action.id}).hash must be string`);
  }
  if (raw.ok && raw.changed && (!raw.hash || raw.hash === baseHash)) {
    throw new TypeError(`evaluate(${action.id}) changed=true requires non-empty hash != base.hash`);
  }
  if (typeof raw.ms !== 'number' || !Number.isFinite(raw.ms) || raw.ms < 0) {
    throw new TypeError(`evaluate(${action.id}).ms must be finite number >= 0`);
  }
  const validObj = raw.signals && typeof raw.signals === 'object' && !Array.isArray(raw.signals);
  if (raw.ok ? !validObj : raw.signals !== null && !validObj) {
    throw new TypeError(`evaluate(${action.id}).signals must be an object${raw.ok ? '' : ' or null'}`);
  }
  const { project: _p, svg: _s, rawSvg: _rs, ...rest } = raw;
  return {
    id: action.id,
    family: action.family,
    ok: rest.ok,
    reason: rest.reason ?? '',
    changed: rest.changed,
    hash: rest.hash,
    ms: rest.ms,
    signals: validObj ? rest.signals : {},
  };
}

export function scanHouse(houseId, deps) {
  const { lib, house, outDir, actions, applyAction, createContext, evaluate } = deps;
  const expectedIds = actions.map((a) => a.id);
  const outPath = path.join(outDir, `${houseId}.json`);

  if (fs.existsSync(outPath)) {
    const existing = JSON.parse(fs.readFileSync(outPath, 'utf8'));
    if (!sameIds(existing.actionIds, expectedIds)) {
      throw new Error(`actionIds version mismatch in ${outPath}`);
    }
    return { id: houseId, skipped: true, path: outPath };
  }

  const ctx = createContext(lib, house);
  const baseJson = stableJson(ctx.project);
  const rows = [];

  for (const action of actions) {
    let nextProject;
    try {
      nextProject = applyAction(structuredClone(ctx.project), action);
    } catch (err) {
      if (err instanceof InapplicableError || (err instanceof Error && err.constructor === Error)) {
        rows.push({
          id: action.id,
          family: action.family,
          ok: false,
          reason: 'inapplicable',
          detail: err.message,
          changed: false,
          hash: ctx.base.hash,
          ms: 0,
          signals: {},
        });
        continue;
      }
      throw err;
    }

    if (stableJson(nextProject) === baseJson) {
      rows.push({
        id: action.id,
        family: action.family,
        ok: false,
        reason: 'unchanged-input',
        changed: false,
        hash: ctx.base.hash,
        ms: 0,
        signals: {},
      });
      continue;
    }

    const res = evaluate(ctx, nextProject, [action.family]);
    rows.push(sanitizeResult(action, res, ctx.base.hash));
  }

  const payload = { id: houseId, base: ctx.base, actionIds: expectedIds, rows };
  writeJsonAtomic(outPath, payload);
  return { id: houseId, skipped: false, path: outPath, count: rows.length };
}

function parseCliArgs(argv) {
  const houseIds = [];
  let outDir = DEFAULT_OUT_DIR;
  let housesDir = DEFAULT_HOUSES_DIR;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--out' && i + 1 < argv.length) outDir = argv[++i];
    else if (arg === '--houses' && i + 1 < argv.length) housesDir = argv[++i];
    else if (!arg.startsWith('--')) houseIds.push(arg);
  }
  return { houseIds, outDir, housesDir };
}

async function runCli() {
  const { houseIds, outDir, housesDir } = parseCliArgs(process.argv.slice(2));
  if (!houseIds.length) {
    throw new TypeError('Usage: node tools/hybrid/gf8/scan.mjs h01 [h02 ...] [--out <dir>]');
  }

  // Lazy imports so unit tests can inject mocks without loading fresh/
  const { load } = await import('../fresh/world33/cases.mjs');
  const { DEFAULT_SITE, loadHouse } = await import('../gf5/measure.mjs');
  const { ACTIONS, applyAction } = await import('./actions.mjs');
  const { createContext, evaluate } = await import('./engine.mjs');

  const resolvedOut = path.resolve(process.cwd(), outDir);
  const resolvedHouses = path.resolve(process.cwd(), housesDir);
  const { lib } = load(DEFAULT_SITE);

  for (const id of houseIds) {
    const house = loadHouse({ id, dir: path.join(resolvedHouses, id) });
    const info = scanHouse(id, {
      lib,
      house,
      outDir: resolvedOut,
      actions: ACTIONS,
      applyAction,
      createContext,
      evaluate,
    });
    const status = info.skipped ? 'skip' : `ok (${info.count} actions)`;
    process.stdout.write(`${id}: ${status}\n`);
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch((err) => {
    process.stderr.write(`${err?.stack ?? err}\n`);
    process.exit(1);
  });
}

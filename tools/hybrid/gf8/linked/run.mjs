import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const DEFAULT_HOUSES_DIR = 'outputs/gf7/series471/source/houses';
const DEFAULT_GF8_ROWS_DIR = 'outputs/gf8/rows';
const DEFAULT_OUT_DIR = 'outputs/gf8-linked/rows';
const ROOFS = Object.freeze(['flat', 'shed', 'hip', 'gable']);
const MAX_OPTIONS = 5;

function writeJsonAtomic(filePath, payload) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, `${JSON.stringify(payload)}\n`, 'utf8');
  fs.renameSync(tmp, filePath);
}

export function computeTargets(baseRoof) {
  if (!ROOFS.includes(baseRoof)) {
    throw new Error(`Unsupported base roof: ${String(baseRoof)}`);
  }
  return [...ROOFS.filter((r) => r !== baseRoof), 'wood'];
}

function diffChangedFields(baseProject, nextProject) {
  const changed = [];
  for (const section of ['input', 'yard']) {
    const b = baseProject?.[section] || {};
    const n = nextProject?.[section] || {};
    const keys = new Set([...Object.keys(b), ...Object.keys(n)]);
    for (const k of keys) {
      if (JSON.stringify(b[k]) !== JSON.stringify(n[k])) {
        changed.push(`${section}.${k}`);
      }
    }
  }
  return changed.sort();
}

function validateOptionList(list, target) {
  if (!Array.isArray(list) || list.length === 0) {
    throw new Error(`options(${target}) must return non-empty array`);
  }
  if (list.length > MAX_OPTIONS) {
    throw new Error(`options(${target}) returned ${list.length} items, max is ${MAX_OPTIONS}`);
  }
  if (!list[0] || list[0].name !== 'direct') {
    throw new Error(`options(${target}) first item must have name="direct"`);
  }
  for (const item of list) {
    if (!item || typeof item.name !== 'string' || !item.name || !item.project || typeof item.project !== 'object') {
      throw new TypeError(`Invalid option entry for target=${target}`);
    }
  }
}

function validateInspectResult(raw, target, optName) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new TypeError(`inspectOption(${target}, ${optName}) must return an object`);
  }
  for (const key of ['ok', 'met', 'clean']) {
    if (typeof raw[key] !== 'boolean') {
      throw new TypeError(`inspectOption(${target}, ${optName}).${key} must be boolean`);
    }
  }
  return {
    ok: raw.ok,
    reason: typeof raw.reason === 'string' ? raw.reason : '',
    met: raw.met,
    clean: raw.clean,
    hash: typeof raw.hash === 'string' ? raw.hash : '',
    signals: raw.signals && typeof raw.signals === 'object' ? raw.signals : null,
    facts: raw.facts && typeof raw.facts === 'object' ? raw.facts : {},
  };
}

function pickWinner(trials) {
  let bestIdx = null;
  let best = null;
  for (let i = 0; i < trials.length; i++) {
    const t = trials[i];
    if (!t.ok || !t.met) continue;
    if (best === null) {
      bestIdx = i;
      best = t;
      continue;
    }
    if (t.clean && !best.clean) {
      bestIdx = i;
      best = t;
      continue;
    }
    if (t.clean === best.clean && t.changedFields.length < best.changedFields.length) {
      bestIdx = i;
      best = t;
    }
  }
  return bestIdx;
}

export function runHouse(houseId, deps) {
  const { lib, house, outDir, expectedBaseHash, createContext, options, inspectOption } = deps;
  const outPath = path.join(outDir, `${houseId}.json`);
  if (fs.existsSync(outPath)) {
    throw new Error(`Output file already exists: ${outPath}`);
  }

  const ctx = createContext(lib, house);
  if (!ctx?.base?.hash) {
    throw new Error(`createContext(${houseId}) missing base.hash`);
  }
  if (typeof expectedBaseHash !== 'string' || expectedBaseHash.length === 0) {
    throw new Error(`expectedBaseHash must be a non-empty string for ${houseId}`);
  }
  if (ctx.base.hash !== expectedBaseHash) {
    throw new Error(`base.hash mismatch for ${houseId}: got ${ctx.base.hash}, expected ${expectedBaseHash}`);
  }

  const targets = computeTargets(ctx.project?.input?.roof);
  const jobs = [];

  for (const target of targets) {
    const list = options(structuredClone(ctx.project), target);
    validateOptionList(list, target);

    const trials = [];
    const candidateProjects = [];

    for (let i = 0; i < list.length; i++) {
      const opt = list[i];
      const changedFields = diffChangedFields(ctx.project, opt.project);
      const checked = validateInspectResult(
        inspectOption(ctx, structuredClone(opt.project), target),
        target,
        opt.name
      );
      trials.push({ name: opt.name, ...checked, changedFields });
      candidateProjects.push(opt.project);

      if (i === 0 && checked.ok && checked.met) {
        break;
      }
    }

    const winner = pickWinner(trials);
    jobs.push({
      target,
      trials,
      winner,
      project: winner === null ? null : candidateProjects[winner],
    });
  }

  const payload = { id: houseId, base: ctx.base, jobs };
  writeJsonAtomic(outPath, payload);
  return { id: houseId, path: outPath, jobsCount: jobs.length };
}

function parseCliArgs(argv) {
  const houseIds = [];
  let outDir = DEFAULT_OUT_DIR;
  let housesDir = DEFAULT_HOUSES_DIR;
  let gf8RowsDir = DEFAULT_GF8_ROWS_DIR;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--out' && i + 1 < argv.length) outDir = argv[++i];
    else if (arg === '--houses' && i + 1 < argv.length) housesDir = argv[++i];
    else if (arg === '--gf8-rows' && i + 1 < argv.length) gf8RowsDir = argv[++i];
    else if (!arg.startsWith('--')) houseIds.push(arg);
  }
  return { houseIds, outDir, housesDir, gf8RowsDir };
}

async function runCli() {
  const { houseIds, outDir, housesDir, gf8RowsDir } = parseCliArgs(process.argv.slice(2));
  if (!houseIds.length) {
    throw new TypeError('Usage: node tools/hybrid/gf8/linked/run.mjs h01 [h02 ...] [--out outputs/gf8-linked/rows]');
  }

  const { load } = await import('../../fresh/world33/cases.mjs');
  const { DEFAULT_SITE, loadHouse } = await import('../../gf5/measure.mjs');
  const { createContext } = await import('../engine.mjs');
  const { options } = await import('./options.mjs');
  const { inspectOption } = await import('./check.mjs');

  const resolvedOut = path.resolve(process.cwd(), outDir);
  const resolvedHouses = path.resolve(process.cwd(), housesDir);
  const resolvedGf8Rows = path.resolve(process.cwd(), gf8RowsDir);
  const { lib } = load(DEFAULT_SITE);

  for (const id of houseIds) {
    const gf8RowPath = path.join(resolvedGf8Rows, `${id}.json`);
    if (!fs.existsSync(gf8RowPath)) {
      throw new Error(`Missing GF8 base row for hash check: ${gf8RowPath}`);
    }
    const gf8Row = JSON.parse(fs.readFileSync(gf8RowPath, 'utf8'));
    const house = loadHouse({ id, dir: path.join(resolvedHouses, id) });
    const info = runHouse(id, {
      lib,
      house,
      outDir: resolvedOut,
      expectedBaseHash: gf8Row?.base?.hash,
      createContext,
      options,
      inspectOption,
    });
    process.stdout.write(`${id}: ok (${info.jobsCount} jobs) -> ${info.path}\n`);
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch((err) => {
    process.stderr.write(`${err?.stack ?? err}\n`);
    process.exit(1);
  });
}

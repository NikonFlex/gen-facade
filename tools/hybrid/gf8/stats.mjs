import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const DEFAULT_ROWS_DIR = 'outputs/gf8/rows';
const DEFAULT_OUT_FILE = 'outputs/gf8/stats.json';
const EXPECTED_HOUSES = 48;

function writeJsonAtomic(filePath, payload) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const tmp = `${filePath}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, `${JSON.stringify(payload, null, 2)}\n`, 'utf8');
  fs.renameSync(tmp, filePath);
}

function sameIds(a, b) {
  return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((v, i) => v === b[i]);
}

function bump(map, key) {
  if (!key) return;
  map[key] = (map[key] || 0) + 1;
}

const DEFAULT_HOUSES = Array.from(
  { length: EXPECTED_HOUSES },
  (_, idx) => `h${String(idx + 1).padStart(2, '0')}.json`
);

function validateHouseFile(data, file, actionsById, expectedIds) {
  const stem = path.basename(file, '.json');
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error(`House file ${file} must be a JSON object`);
  }
  if (data.id !== stem) {
    throw new Error(`id mismatch in ${file}: got ${String(data.id)}, expected ${stem}`);
  }
  if (!data.base || typeof data.base.hash !== 'string' || !data.base.hash) {
    throw new Error(`Missing base.hash in ${file}`);
  }
  if (!sameIds(data.actionIds, expectedIds)) {
    throw new Error(`actionIds mismatch in ${file}`);
  }
  if (!Array.isArray(data.rows) || data.rows.length !== expectedIds.length) {
    throw new Error(`rows length mismatch in ${file}`);
  }
  const seen = new Set();
  for (const row of data.rows) {
    if (!row || typeof row !== 'object') {
      throw new Error(`Invalid row in ${file}`);
    }
    if (seen.has(row.id)) {
      throw new Error(`Duplicate row id ${row.id} in ${file}`);
    }
    seen.add(row.id);
    const meta = actionsById.get(row.id);
    if (!meta) {
      throw new Error(`Unknown action ${row.id} in ${file}`);
    }
    if (row.family !== meta.family) {
      throw new Error(`Wrong family for ${row.id} in ${file}: got ${row.family}, expected ${meta.family}`);
    }
    if (typeof row.ok !== 'boolean' || typeof row.changed !== 'boolean') {
      throw new Error(`ok and changed must be boolean for ${row.id} in ${file}`);
    }
    if (row.ok && row.changed && (typeof row.hash !== 'string' || !row.hash || row.hash === data.base.hash)) {
      throw new Error(`Invalid hash for changed action ${row.id} in ${file}`);
    }
  }
}

export function computeStats(rowsDir, actions, options = {}) {
  const expectedCount = options.expectedHouses ?? EXPECTED_HOUSES;
  const expectedIds = actions.map((a) => a.id);
  const actionsById = new Map(actions.map((a) => [a.id, a]));
  const files = fs.existsSync(rowsDir)
    ? fs.readdirSync(rowsDir).filter((f) => f.endsWith('.json')).sort()
    : [];

  if (files.length !== expectedCount) {
    throw new Error(`Expected exactly ${expectedCount} house rows in ${rowsDir}, got ${files.length}`);
  }
  if (expectedCount === EXPECTED_HOUSES && !sameIds(files, DEFAULT_HOUSES)) {
    throw new Error(`Expected exact house files h01.json..h48.json in ${rowsDir}`);
  }

  const reasons = {};
  const actionMap = new Map(
    actions.map((a) => [
      a.id,
      {
        id: a.id,
        family: a.family,
        label: a.label,
        okCount: 0,
        changedCount: 0,
        refusedCount: 0,
        msSum: 0,
        reasons: {},
        hashes: new Set(),
      },
    ])
  );
  const uniqueHashesByHouse = {};

  for (const file of files) {
    const data = JSON.parse(fs.readFileSync(path.join(rowsDir, file), 'utf8'));
    validateHouseFile(data, file, actionsById, expectedIds);
    const houseHashes = new Set();
    for (const row of data.rows) {
      const entry = actionMap.get(row.id);
      entry.msSum += Number.isFinite(row.ms) ? Number(row.ms) : 0;
      if (row.ok && row.changed) {
        entry.okCount += 1;
        entry.changedCount += 1;
        entry.hashes.add(row.hash);
        houseHashes.add(row.hash);
      } else {
        if (!row.ok) entry.refusedCount += 1;
        else entry.okCount += 1;
        const reasonKey = row.reason || (row.ok ? 'no-effect' : 'unknown-refusal');
        bump(reasons, reasonKey);
        bump(entry.reasons, reasonKey);
      }
    }
    uniqueHashesByHouse[data.id] = houseHashes.size;
  }

  const actionSummaries = actions.map((a) => {
    const e = actionMap.get(a.id);
    return {
      id: e.id,
      family: e.family,
      label: e.label,
      okCount: e.okCount,
      changedCount: e.changedCount,
      coverage: e.changedCount,
      refusedCount: e.refusedCount,
      reasons: e.reasons,
      meanMs: Number((e.msSum / expectedCount).toFixed(3)),
      uniqueHashes: e.hashes.size,
    };
  });

  const byFamily = {};
  for (const a of actionSummaries) {
    if (!byFamily[a.family]) {
      byFamily[a.family] = {
        family: a.family,
        totalActions: 0,
        workingActions: 0,
        coverageGe24: 0,
        okCount: 0,
        changedCount: 0,
        refusedCount: 0,
      };
    }
    const fam = byFamily[a.family];
    fam.totalActions += 1;
    if (a.coverage >= 1) fam.workingActions += 1;
    if (a.coverage >= 24) fam.coverageGe24 += 1;
    fam.okCount += a.okCount;
    fam.changedCount += a.changedCount;
    fam.refusedCount += a.refusedCount;
  }

  const hashCounts = Object.values(uniqueHashesByHouse);
  return {
    housesCount: files.length,
    actionsCount: actions.length,
    workingActionsCount: actionSummaries.filter((a) => a.coverage >= 1).length,
    actionsCoverageGe24: actionSummaries.filter((a) => a.coverage >= 24).length,
    uniqueHashes: {
      min: hashCounts.length ? Math.min(...hashCounts) : 0,
      max: hashCounts.length ? Math.max(...hashCounts) : 0,
      mean: hashCounts.length
        ? Number((hashCounts.reduce((acc, v) => acc + v, 0) / hashCounts.length).toFixed(2))
        : 0,
      byHouse: uniqueHashesByHouse,
    },
    byFamily,
    reasons,
    actions: actionSummaries,
  };
}

function parseCliArgs(argv) {
  let rowsDir = DEFAULT_ROWS_DIR;
  let outFile = DEFAULT_OUT_FILE;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--rows' && i + 1 < argv.length) rowsDir = argv[++i];
    else if (arg === '--out' && i + 1 < argv.length) outFile = argv[++i];
  }
  return { rowsDir, outFile };
}

async function runCli() {
  const { rowsDir, outFile } = parseCliArgs(process.argv.slice(2));
  const { ACTIONS } = await import('./actions.mjs');
  const summary = computeStats(path.resolve(process.cwd(), rowsDir), ACTIONS);
  const resolvedOut = path.resolve(process.cwd(), outFile);
  writeJsonAtomic(resolvedOut, summary);
  process.stdout.write(
    `GF8 stats: ${summary.housesCount} houses, ${summary.workingActionsCount}/${summary.actionsCount} working actions, ` +
      `${summary.actionsCoverageGe24} with coverage>=24 -> ${resolvedOut}\n`
  );
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch((err) => {
    process.stderr.write(`${err?.stack ?? err}\n`);
    process.exit(1);
  });
}

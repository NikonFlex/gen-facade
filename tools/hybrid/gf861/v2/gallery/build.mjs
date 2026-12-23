import { execFileSync } from 'node:child_process';
import { copyFileSync, existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { buildGallery } from '../../gallery/build.mjs';
import { compareAgainstBaselines, enrichHouseDetail } from './postprocess.mjs';

const HERE = fileURLToPath(new URL('./', import.meta.url));
const V2_ASSETS = ['index.html', 'style.css', 'view.js'];
const PACK_ZIP_PY = join(HERE, 'pack_zip.py');
const INDEX_PREFIX = 'globalThis.GF861_INDEX = ';

function readJson(filePath) {
  return JSON.parse(readFileSync(filePath, 'utf8'));
}

function readHouseChunk(filePath) {
  const src = readFileSync(filePath, 'utf8');
  let captured = null;
  const previous = globalThis.GF861_RECEIVE_HOUSE;
  globalThis.GF861_RECEIVE_HOUSE = (id, payload) => {
    captured = { id, payload };
  };
  try {
    new Function(src)();
  } finally {
    if (previous === undefined) delete globalThis.GF861_RECEIVE_HOUSE;
    else globalThis.GF861_RECEIVE_HOUSE = previous;
  }
  if (!captured) throw new Error(`Не удалось разобрать чанк дома: ${filePath}`);
  return captured;
}

function patchIndex(indexData, houseStatsById) {
  let agentBeatsOnce = 0;
  let totalInvalidJson = 0;
  for (const house of indexData.houses ?? []) {
    const extra = houseStatsById.get(house.id);
    house.hasGraph = Boolean(extra?.hasGraph);
    for (const [briefId, methodMap] of Object.entries(house.tasks ?? {})) {
      const comparisons = compareAgainstBaselines(methodMap);
      for (const [methodId, summary] of Object.entries(methodMap)) {
        const mExtra = extra?.tasks?.[`${briefId}:${methodId}`] ?? {};
        summary.invalidJsonCount = mExtra.invalidJsonCount ?? 0;
        summary.patchCount = mExtra.patchCount ?? 0;
        summary.roundsCount = mExtra.roundsCount ?? 0;
        totalInvalidJson += summary.invalidJsonCount;
        if (methodId === 'agent') {
          const vsOnce = comparisons.once?.verdict ?? null;
          summary.agentVsOnce = vsOnce;
          summary.agentBeatsOnce = vsOnce === 'win';
          if (vsOnce === 'win') agentBeatsOnce += 1;
        }
      }
    }
  }
  const kpis = indexData.kpis ?? {};
  const zeroPortfolios = (kpis.agentPortfolioTasks ?? 0) === 0 && (kpis.agentSingleTasks ?? 0) === 0;
  const safeDefault = indexData.defaultHouseId || indexData.houses?.[0]?.id || null;
  return {
    ...indexData,
    version: 'v0.2',
    teacher: 'Teacher',
    zeroPortfolios,
    defaultHouseId: safeDefault,
    kpis: { ...kpis, agentBeatsOnce, totalInvalidJson },
  };
}

export function buildV2Gallery(options = {}) {
  const runDir = resolve(options.runDir ?? 'outputs/gf861-v2');
  const galleryDir = resolve(options.outDir ?? join(runDir, 'gallery'));
  const zipPath = resolve(options.zipPath ?? join(galleryDir, 'GF861.zip'));

  // Reuse v0.1 build pipeline for SVG caching, studio bundling, reference packaging, and safe --out checks.
  buildGallery({ ...options, runDir, outDir: galleryDir, skipZip: true });

  const indexPath = join(galleryDir, 'gallery-index.js');
  const rawIndex = readFileSync(indexPath, 'utf8');
  if (!rawIndex.startsWith(INDEX_PREFIX)) {
    throw new Error(`Неожиданный формат ${indexPath}`);
  }
  const indexData = JSON.parse(rawIndex.slice(INDEX_PREFIX.length).trim().replace(/;$/, ''));
  const houseStatsById = new Map();

  for (const houseEntry of indexData.houses ?? []) {
    const rawPath = join(runDir, 'raw', `${houseEntry.id}.json`);
    const raw = existsSync(rawPath) ? readJson(rawPath) : { tasks: [], graph: null };
    const chunkPath = join(galleryDir, houseEntry.dataFile);
    const { id, payload } = readHouseChunk(chunkPath);
    enrichHouseDetail(payload, raw, houseEntry.tasks);

    const taskStats = {};
    for (const [briefId, methodMap] of Object.entries(payload.tasks ?? {})) {
      for (const [methodId, taskDetail] of Object.entries(methodMap)) {
        const trials = taskDetail.trials ?? [];
        taskStats[`${briefId}:${methodId}`] = {
          invalidJsonCount: trials.filter((t) => t.invalidJson).length,
          patchCount: trials.filter((t) => Boolean(t.patch)).length,
          roundsCount: (taskDetail.roundSummary ?? []).length,
        };
      }
    }
    houseStatsById.set(houseEntry.id, { hasGraph: Boolean(payload.graph), tasks: taskStats });

    writeFileSync(
      chunkPath,
      `globalThis.GF861_RECEIVE_HOUSE(${JSON.stringify(id)}, ${JSON.stringify(payload)});\n`,
      'utf8',
    );
  }

  for (const asset of V2_ASSETS) {
    copyFileSync(join(HERE, asset), join(galleryDir, asset));
  }

  const nextIndex = patchIndex(indexData, houseStatsById);
  writeFileSync(indexPath, `${INDEX_PREFIX}${JSON.stringify(nextIndex)};\n`, 'utf8');

  if (!options.skipZip) {
    execFileSync('python3', [PACK_ZIP_PY, galleryDir, zipPath], { stdio: 'pipe' });
  }

  return {
    runDir,
    galleryDir,
    zipPath: options.skipZip ? null : zipPath,
    houses: (nextIndex.houses ?? []).length,
    zeroPortfolios: nextIndex.zeroPortfolios,
    svgStats: nextIndex.svgStats,
  };
}

function parseCliArgs(argv) {
  const args = { runDir: null, outDir: null, studioPath: null, skipZip: false };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === '--out' && argv[i + 1]) args.outDir = argv[++i];
    else if (token === '--studio' && argv[i + 1]) args.studioPath = argv[++i];
    else if (token === '--skip-zip') args.skipZip = true;
    else if (!token.startsWith('--') && !args.runDir) args.runDir = token;
  }
  if (!args.runDir) args.runDir = 'outputs/gf861-v2';
  return args;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const opts = parseCliArgs(process.argv.slice(2));
  const report = buildV2Gallery(opts);
  console.log(
    `GF861 v0.2 gallery ready: ${report.galleryDir} (houses=${report.houses}, zeroPortfolios=${report.zeroPortfolios}, uniqueSheets=${report.svgStats?.uniqueSheets ?? 0}, zip=${report.zipPath ?? 'skipped'})`,
  );
}

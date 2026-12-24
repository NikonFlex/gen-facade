import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import {
  copyFileSync,
  existsSync,
  lstatSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import {
  BRIEFS,
  UI_LABELS,
  classifyTask,
  isValidTrial,
  safeSlug,
  validPortfolioSlots,
} from '../../gallery/labels.mjs';
import { createSvgCache } from '../../gallery/render.mjs';
import {
  V3_METHODS,
  chooseInterestingHouseId,
  computeDatasetSummary,
  computeTaskSummary,
  enrichV3HouseDetail,
} from './metrics.mjs';

const HERE = fileURLToPath(new URL('./', import.meta.url));
const STATIC_ASSETS = ['index.html', 'style.css', 'view.js'];
const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';
const PACK_ZIP_PY = join(HERE, 'pack_zip.py');
const MARKER_FILE = '.gf861-v3-gallery';
const MANAGED_PATHS = ['data', 'svg', 'studio', ...STATIC_ASSETS, 'gallery-index.js', 'GF861-v3.zip'];

function readJson(filePath) {
  return JSON.parse(readFileSync(filePath, 'utf8'));
}

function validateStudioPath(studioPath) {
  const chosen = studioPath ?? process.env.GF861_STUDIO ?? DEFAULT_STUDIO;
  if (!existsSync(chosen)) {
    throw new Error(`Не найден бандл Studio 3.7: ${chosen}. Передайте --studio <path>.`);
  }
  const content = readFileSync(chosen, 'utf8');
  if (!content.includes('gf25=')) {
    throw new Error(`Файл Studio 3.7 не поддерживает #gf25=: ${chosen}`);
  }
  return chosen;
}

function prepareSafeDir(galleryDir) {
  if (existsSync(galleryDir)) {
    const stat = lstatSync(galleryDir);
    if (!stat.isDirectory() || stat.isSymbolicLink()) {
      throw new Error(`Целевой путь --out не является каталогом: ${galleryDir}`);
    }
    const entries = readdirSync(galleryDir);
    const hasMarker = existsSync(join(galleryDir, MARKER_FILE)) || existsSync(join(galleryDir, 'gallery-index.js'));
    if (entries.length > 0 && !hasMarker) {
      throw new Error(`Целевой каталог --out непустой и не похож на галерею v0.3: ${galleryDir}`);
    }
    for (const rel of MANAGED_PATHS) {
      const target = join(galleryDir, rel);
      if (existsSync(target)) rmSync(target, { recursive: true, force: true });
    }
  } else {
    mkdirSync(galleryDir, { recursive: true });
  }
  writeFileSync(join(galleryDir, MARKER_FILE), 'gf861-v3-gallery\n', 'utf8');
  mkdirSync(join(galleryDir, 'data/houses'), { recursive: true });
  mkdirSync(join(galleryDir, 'studio'), { recursive: true });
}

function enrichTrial(trial, house, svgCache, hashWarnings) {
  if (!isValidTrial(trial)) {
    return {
      slot: trial.slot,
      program: trial.program ?? null,
      score: 0,
      full: false,
      eligible: false,
      light: null,
      other: trial.other ?? null,
      privacy: null,
      checks: trial.checks ?? {},
      gates: trial.gates ?? {},
      svgViews: null,
      hashMismatch: false,
      result: {
        ok: false,
        calls: trial.result?.calls ?? 0,
        reason: trial.result?.reason ?? 'Причина отказа не указана',
        diagnostics: Array.isArray(trial.result?.diagnostics) ? trial.result.diagnostics : [],
      },
    };
  }
  const views = svgCache.renderProject(trial.result.project, house);
  const declaredHash = trial.result.hash || '';
  const hashMismatch = Boolean(declaredHash && declaredHash !== views.hash);
  if (hashMismatch) {
    hashWarnings.push({ house: house.id, slot: trial.slot, expected: declaredHash, actual: views.hash });
  }
  return {
    slot: trial.slot,
    program: trial.program ?? null,
    score: Number(trial.score ?? 0),
    full: Boolean(trial.full),
    eligible: trial.eligible !== false,
    light: trial.light ?? null,
    other: trial.other ?? null,
    privacy: trial.privacy ?? null,
    checks: trial.checks ?? {},
    gates: trial.gates ?? {},
    hashMismatch,
    svgViews: { sheet: views.sheet, plan: views.plan, walls: views.walls, wallCount: views.wallCount },
    result: {
      ok: true,
      calls: trial.result.calls ?? 0,
      reason: trial.result.reason ?? '',
      diagnostics: Array.isArray(trial.result.diagnostics) ? trial.result.diagnostics : [],
      project: trial.result.project,
      lux: trial.result.lux ?? {},
      rays201: trial.result.rays201 ?? {},
      quality: trial.result.quality ?? {},
      applied: trial.result.applied ?? [],
      skipped: trial.result.skipped ?? [],
      log: trial.result.log ?? [],
      hash: declaredHash || views.hash,
      renderedHash: views.hash,
      windows: trial.result.windows ?? [],
    },
  };
}

function buildHouseBundle(house, raw, briefIds, svgCache, hashWarnings) {
  const byBrief = new Map();
  for (const briefId of briefIds) byBrief.set(briefId, {});
  for (const task of raw.tasks ?? []) {
    if (!byBrief.has(task.brief)) byBrief.set(task.brief, {});
    byBrief.get(task.brief)[task.method] = task;
  }

  const tasksDetail = {};
  const tasksSummary = {};
  const wallCount = house.plan?.pts?.length ?? house.project?.input?.points?.length ?? 0;

  for (const [briefId, methodMap] of byBrief.entries()) {
    tasksDetail[briefId] = {};
    tasksSummary[briefId] = {};
    for (const method of V3_METHODS) {
      const task = methodMap[method.id] ?? { brief: briefId, method: method.id, intent: [], trials: [], portfolio: [], front: [] };
      const renderedBySlot = new Map();
      const trials = (task.trials ?? []).map((trial) => {
        const enriched = enrichTrial(trial, house, svgCache, hashWarnings);
        if (enriched.svgViews) renderedBySlot.set(enriched.slot, enriched.svgViews);
        return enriched;
      });
      tasksDetail[briefId][method.id] = {
        brief: briefId,
        method: method.id,
        status: classifyTask(task),
        portfolio: validPortfolioSlots(task),
        front: Array.isArray(task.front) ? task.front : [],
        trials,
      };
      tasksSummary[briefId][method.id] = computeTaskSummary(task, methodMap, renderedBySlot);
    }
  }

  const slug = safeSlug(house.id);
  const defaultPlanSvg = svgCache.renderDefaultPlan(house, slug);
  const rooms = (house.plan?.floors ?? []).flatMap((f) => f.rooms ?? []);
  const floorsCount = house.project?.input?.floors ?? house.plan?.floors?.length ?? 1;

  const detail = {
    id: house.id,
    slug,
    outline: house.outline ?? house.project?.input?.plan ?? 'custom',
    scheme: house.plan?.scheme ?? '',
    floors: floorsCount,
    wallCount,
    rooms: rooms.map((r) => ({ id: r.id, name: r.name, use: r.use, area: r.area })),
    defaultPlanSvg,
    hasPlot: Boolean(house.project?.input?.plot),
    neighboursCount: (house.project?.input?.neighbours ?? []).length,
    tasks: tasksDetail,
  };
  enrichV3HouseDetail(detail, raw, tasksSummary);

  const indexEntry = {
    id: house.id,
    slug,
    outline: detail.outline,
    scheme: detail.scheme,
    floors: floorsCount,
    wallCount,
    defaultPlanSvg,
    hasGraph: Boolean(detail.graph),
    dataFile: `data/houses/${slug}.js`,
    tasks: tasksSummary,
  };
  return { detail, indexEntry };
}

function loadOptionalV2Comparison(runDir, explicitPath) {
  const candidates = [
    explicitPath,
    join(runDir, 'v2-comparison.json'),
    resolve('outputs/gf861-v2/summary.json'),
  ].filter(Boolean);
  for (const filePath of candidates) {
    if (!existsSync(filePath)) continue;
    try {
      const data = readJson(filePath);
      if (data && (data.estimates || data.methods)) {
        return { source: filePath, data };
      }
    } catch {
      return null;
    }
  }
  return null;
}

export function buildV3Gallery(options = {}) {
  const runDir = resolve(options.runDir ?? 'outputs/gf861-v3');
  const galleryDir = resolve(options.outDir ?? join(runDir, 'gallery'));
  const zipPath = resolve(options.zipPath ?? join(galleryDir, 'GF861-v3.zip'));
  const studioSource = validateStudioPath(options.studioPath);

  const panelPath = join(runDir, 'panel.json');
  assert.ok(existsSync(panelPath), `Не найден ${panelPath}`);
  const panel = readJson(panelPath);
  const briefs = Array.isArray(panel.briefs) && panel.briefs.length > 0 ? panel.briefs : BRIEFS;
  const briefIds = briefs.map((b) => b.id);

  prepareSafeDir(galleryDir);
  const svgCache = createSvgCache(join(galleryDir, 'svg'));
  const hashWarnings = [];
  const housesIndex = [];
  const usedSlugs = new Set();

  for (const house of panel.houses ?? []) {
    const rawPath = join(runDir, 'raw', `${house.id}.json`);
    assert.ok(existsSync(rawPath), `Не найден ${rawPath}`);
    const raw = readJson(rawPath);
    const { detail, indexEntry } = buildHouseBundle(house, raw, briefIds, svgCache, hashWarnings);
    assert.ok(!usedSlugs.has(indexEntry.slug), `Конфликт slug: ${indexEntry.slug}`);
    usedSlugs.add(indexEntry.slug);
    writeFileSync(
      join(galleryDir, indexEntry.dataFile),
      `globalThis.GF861_V3_RECEIVE_HOUSE(${JSON.stringify(detail.id)}, ${JSON.stringify(detail)});\n`,
      'utf8',
    );
    housesIndex.push(indexEntry);
  }

  for (const asset of STATIC_ASSETS) copyFileSync(join(HERE, asset), join(galleryDir, asset));
  copyFileSync(studioSource, join(galleryDir, 'studio/index.html'));

  const computedSummary = computeDatasetSummary(housesIndex, briefIds);
  const defaultHouseId = chooseInterestingHouseId(housesIndex, briefIds);
  const zeroPortfolios =
    computedSummary.methods.full.portfolioGe2Count === 0 &&
    computedSummary.methods.full.singleCount === 0;
  const v2Comparison = options.includeV2Comparison === false
    ? null
    : loadOptionalV2Comparison(runDir, options.v2SummaryPath);

  const summaryPath = join(runDir,'summary.json');
  const metrics = existsSync(summaryPath) ? readJson(summaryPath) : null;
  const indexData = {
    experiment: metrics && {estimates:metrics.estimates, totals:metrics.totals},
    version: 'v0.3',
    generatedAt: new Date().toISOString(),
    defaultHouseId,
    zeroPortfolios,
    briefs,
    methods: V3_METHODS,
    computedSummary,
    v2Comparison,
    svgStats: svgCache.stats(),
    hashWarningsCount: hashWarnings.length,
    labels: UI_LABELS,
    houses: housesIndex,
  };
  writeFileSync(
    join(galleryDir, 'gallery-index.js'),
    `globalThis.GF861_V3_INDEX = ${JSON.stringify(indexData)};\n`,
    'utf8',
  );

  if (!options.skipZip) {
    execFileSync('python3', [PACK_ZIP_PY, galleryDir, zipPath], { stdio: 'pipe' });
  }

  return {
    runDir,
    galleryDir,
    zipPath: options.skipZip ? null : zipPath,
    houses: housesIndex.length,
    defaultHouseId,
    svgStats: svgCache.stats(),
    hashWarnings,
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
  if (!args.runDir) args.runDir = 'outputs/gf861-v3';
  return args;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const report = buildV3Gallery(parseCliArgs(process.argv.slice(2)));
  console.log(
    `GF861 v0.3 gallery ready: ${report.galleryDir} (houses=${report.houses}, default=${report.defaultHouseId}, uniqueSheets=${report.svgStats.uniqueSheets}, cacheHits=${report.svgStats.cacheHits}, zip=${report.zipPath ?? 'skipped'})`,
  );
}

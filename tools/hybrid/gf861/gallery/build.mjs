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
  METHODS,
  TASK_STATUS,
  UI_LABELS,
  classifyTask,
  compareRecommendations,
  isValidTrial,
  pickRecommended,
  safeSlug,
  validPortfolioSlots,
} from './labels.mjs';
import { packageReferences } from './reference.mjs';
import { createSvgCache } from './render.mjs';

const HERE = fileURLToPath(new URL('./', import.meta.url));
const STATIC_ASSETS = ['index.html', 'style.css', 'view.js', 'reference.html', 'reference.js'];
const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';
const PORTABLE_PY = join(HERE, 'portable.py');
const MARKER_FILE = '.gf861-gallery';
const MANAGED_PATHS = ['data', 'svg', 'studio', 'reference', ...STATIC_ASSETS, 'gallery-index.js', 'GF861.zip'];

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

function prepareSafeGalleryDir(galleryDir) {
  if (existsSync(galleryDir)) {
    const stat = lstatSync(galleryDir);
    if (!stat.isDirectory() || stat.isSymbolicLink()) {
      throw new Error(`Целевой путь --out не является обычным каталогом: ${galleryDir}`);
    }
    const entries = readdirSync(galleryDir);
    const hasMarker = existsSync(join(galleryDir, MARKER_FILE)) || existsSync(join(galleryDir, 'gallery-index.js'));
    if (entries.length > 0 && !hasMarker) {
      throw new Error(`Целевой каталог --out непустой и не похож на каталог галереи gf#861: ${galleryDir}`);
    }
    // Remove only our own managed artifacts, never blindly rmSync arbitrary directories.
    for (const rel of MANAGED_PATHS) {
      const target = join(galleryDir, rel);
      if (existsSync(target)) {
        rmSync(target, { recursive: true, force: true });
      }
    }
  } else {
    mkdirSync(galleryDir, { recursive: true });
  }
  writeFileSync(join(galleryDir, MARKER_FILE), 'gf861-gallery-v2\n', 'utf8');
  mkdirSync(join(galleryDir, 'data/houses'), { recursive: true });
  mkdirSync(join(galleryDir, 'studio'), { recursive: true });
}

function programSignature(trial) {
  const p = trial?.program ?? {};
  return JSON.stringify([
    p.style?.id ?? null,
    p.style?.variant ?? null,
    p.roof?.type ?? null,
    p.roof?.form ?? null,
    p.finish ?? null,
    p.composition ?? null,
    p.rhythm ?? null,
    trial?.result?.hash ?? null,
  ]);
}

function summarizeTask(task, allMethods, renderedBySlot) {
  const status = classifyTask(task);
  const trials = task?.trials ?? [];
  const valid = trials.filter(isValidTrial);
  const eligible = valid.filter((t) => t.eligible === true);
  const full = valid.filter((t) => t.full === true);
  const portfolioSlots = validPortfolioSlots(task);
  const validSlotSet = new Set(valid.map((t) => t.slot));
  const front = (task?.front ?? []).filter((slot) => validSlotSet.has(slot));
  // Strict: empty portfolio has score=0, no recommendedSlot, no preview SVG.
  const rec = pickRecommended(task);
  const recViews = rec ? renderedBySlot.get(rec.slot) : null;
  const refusalCodes = [...new Set(
    trials
      .filter((t) => !t?.result?.ok)
      .flatMap((t) => (t?.result?.diagnostics ?? []).map((d) => d.code).filter(Boolean)),
  )];
  const distinctValidCount = new Set(valid.map(programSignature)).size;
  const portfolioTrials = portfolioSlots.map((slot) => trials.find((t) => t.slot === slot)).filter(Boolean);
  const distinctPortfolioCount = new Set(portfolioTrials.map(programSignature)).size;
  const agentBeatsRandom = task?.method === 'agent' ? compareRecommendations(task, allMethods.random) : false;
  const agentBeatsB0 = task?.method === 'agent' ? compareRecommendations(task, allMethods.b0) : false;
  const randomBeatsAgent = task?.method === 'agent' ? compareRecommendations(allMethods.random, task) : false;
  const b0BeatsAgent = task?.method === 'agent' ? compareRecommendations(allMethods.b0, task) : false;
  return {
    status,
    totalTrials: trials.length,
    validCount: valid.length,
    eligibleCount: eligible.length,
    fullCount: full.length,
    portfolioCount: portfolioSlots.length,
    frontCount: front.length,
    distinctValidCount,
    distinctPortfolioCount,
    hasPortfolio: portfolioSlots.length > 0,
    hasValid: valid.length > 0,
    recommendedSlot: rec?.slot ?? null,
    bestScore: rec ? Number(rec.score ?? 0) : 0,
    bestLight: rec?.light ?? null,
    bestPrivacy: rec?.privacy ?? null,
    previewSheetSvg: recViews?.sheet ?? null,
    previewPlanSvg: recViews?.plan ?? null,
    refusalCodes,
    agentBeatsRandom,
    agentBeatsB0,
    agentVsRandom: task?.method === 'agent' ? (agentBeatsRandom ? 'win' : randomBeatsAgent ? 'loss' : 'tie') : null,
    agentVsB0: task?.method === 'agent' ? (agentBeatsB0 ? 'win' : b0BeatsAgent ? 'loss' : 'tie') : null,
  };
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
    svgViews: { sheet: views.sheet, plan: views.plan, floors: views.floors, walls: views.walls, wallCount: views.wallCount },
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
    for (const method of METHODS) {
      const task = methodMap[method.id] ?? { brief: briefId, method: method.id, trials: [], portfolio: [], front: [] };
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
        rounds: (task.choices ?? []).map(c => c.digits),
        feedback: task.history?.[0]?.text ?? '',
        directions: Object.fromEntries((raw.menu ?? []).map(m => [m.digit, m.label])),
        portfolio: validPortfolioSlots(task),
        front: Array.isArray(task.front) ? task.front : [],
        trials,
      };
      tasksSummary[briefId][method.id] = summarizeTask(task, methodMap, renderedBySlot);
    }
  }

  const slug = safeSlug(house.id);
  const defaultPlanSvg = svgCache.renderDefaultPlan(house, slug);
  const rooms = (house.plan?.floors ?? []).flatMap((floor) => floor.rooms ?? []);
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

  const indexEntry = {
    id: house.id,
    slug,
    outline: detail.outline,
    scheme: detail.scheme,
    floors: floorsCount,
    wallCount,
    defaultPlanSvg,
    dataFile: `data/houses/${slug}.js`,
    tasks: tasksSummary,
  };

  return { detail, indexEntry };
}

function chooseDefaultHouseId(housesIndex, briefIds) {
  const firstBrief = briefIds[0] ?? 'light';
  const scored = housesIndex.map((house, order) => {
    const t = house.tasks?.[firstBrief]?.agent;
    const multi = (t?.portfolioCount ?? 0) >= 2 && (t?.distinctPortfolioCount ?? 0) >= 2 ? 1 : 0;
    const beats = t?.agentBeatsRandom ? 1 : 0;
    const pCount = t?.portfolioCount ?? 0;
    const dCount = t?.distinctPortfolioCount ?? 0;
    const score = t?.bestScore ?? 0;
    return { id: house.id, order, multi, beats, pCount, dCount, score };
  });
  scored.sort(
    (a, b) =>
      b.multi - a.multi ||
      b.beats - a.beats ||
      b.dCount - a.dCount ||
      b.pCount - a.pCount ||
      b.score - a.score ||
      a.order - b.order,
  );
  return scored[0]?.id ?? null;
}

function computeKpis(housesIndex, briefIds) {
  let agentPortfolioTasks = 0;
  let agentSingleTasks = 0;
  let agentValidOnlyTasks = 0;
  let agentAllFailedTasks = 0;
  let agentBeatsRandom = 0;
  let agentBeatsB0 = 0;
  let totalAgentTasks = 0;

  for (const h of housesIndex) {
    for (const briefId of briefIds) {
      const t = h.tasks?.[briefId]?.agent;
      if (!t || t.status === TASK_STATUS.MISSING) continue;
      totalAgentTasks += 1;
      if (t.status === TASK_STATUS.PORTFOLIO) agentPortfolioTasks += 1;
      else if (t.status === TASK_STATUS.SINGLE) agentSingleTasks += 1;
      else if (t.status === TASK_STATUS.VALID_ONLY) agentValidOnlyTasks += 1;
      else if (t.status === TASK_STATUS.ALL_FAILED) agentAllFailedTasks += 1;
      if (t.agentBeatsRandom) agentBeatsRandom += 1;
      if (t.agentBeatsB0) agentBeatsB0 += 1;
    }
  }
  return {
    houses: housesIndex.length,
    totalAgentTasks,
    agentPortfolioTasks,
    agentSingleTasks,
    agentValidOnlyTasks,
    agentAllFailedTasks,
    agentBeatsRandom,
    agentBeatsB0,
  };
}

export function buildGallery(options = {}) {
  const runDir = resolve(options.runDir ?? 'outputs/gf861');
  const galleryDir = resolve(options.outDir ?? join(runDir, 'gallery'));
  const zipPath = resolve(options.zipPath ?? join(galleryDir, 'GF861.zip'));
  const studioSource = validateStudioPath(options.studioPath);

  const panelPath = join(runDir, 'panel.json');
  assert.ok(existsSync(panelPath), `Не найден ${panelPath}`);
  const panel = readJson(panelPath);
  const summary = existsSync(join(runDir, 'summary.json')) ? readJson(join(runDir, 'summary.json')) : null;
  const briefs = Array.isArray(panel.briefs) && panel.briefs.length > 0 ? panel.briefs : BRIEFS;
  const briefIds = briefs.map((b) => b.id);

  prepareSafeGalleryDir(galleryDir);

  const svgCache = createSvgCache(join(galleryDir, 'svg'));
  const hashWarnings = [];
  const housesIndex = [];
  const usedSlugs = new Set();

  for (const house of panel.houses ?? []) {
    const rawPath = join(runDir, 'raw', `${house.id}.json`);
    assert.ok(existsSync(rawPath), `Не найден ${rawPath}`);
    const raw = readJson(rawPath);
    const { detail, indexEntry } = buildHouseBundle(house, raw, briefIds, svgCache, hashWarnings);
    assert.ok(!usedSlugs.has(indexEntry.slug), `Конфликт имени файла для дома ${house.id} (${indexEntry.slug})`);
    usedSlugs.add(indexEntry.slug);
    const jsPayload = `globalThis.GF861_RECEIVE_HOUSE(${JSON.stringify(detail.id)}, ${JSON.stringify(detail)});\n`;
    writeFileSync(join(galleryDir, indexEntry.dataFile), jsPayload, 'utf8');
    housesIndex.push(indexEntry);
  }

  for (const asset of STATIC_ASSETS) {
    copyFileSync(join(HERE, asset), join(galleryDir, asset));
  }
  packageReferences(galleryDir);
  copyFileSync(studioSource, join(galleryDir, 'studio/index.html'));

  const indexData = {
    generatedAt: new Date().toISOString(),
    defaultHouseId: chooseDefaultHouseId(housesIndex, briefIds),
    briefs,
    methods: METHODS,
    summary,
    kpis: computeKpis(housesIndex, briefIds),
    svgStats: svgCache.stats(),
    hashWarningsCount: hashWarnings.length,
    hashWarnings: hashWarnings.slice(0, 50),
    labels: UI_LABELS,
    houses: housesIndex,
  };
  writeFileSync(join(galleryDir, 'gallery-index.js'), `globalThis.GF861_INDEX = ${JSON.stringify(indexData)};\n`, 'utf8');

  if (!options.skipZip) {
    execFileSync('python3', [PORTABLE_PY, galleryDir, zipPath], { stdio: 'pipe' });
  }

  return {
    runDir,
    galleryDir,
    zipPath: options.skipZip ? null : zipPath,
    houses: housesIndex.length,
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
  if (!args.runDir) args.runDir = 'outputs/gf861';
  return args;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const opts = parseCliArgs(process.argv.slice(2));
  const report = buildGallery(opts);
  console.log(
    `GF861 gallery ready: ${report.galleryDir} (houses=${report.houses}, uniqueSheets=${report.svgStats.uniqueSheets}, generated=${report.svgStats.generatedCount}, cacheHits=${report.svgStats.cacheHits}, files=${report.svgStats.filesWritten}, hashWarnings=${report.hashWarnings.length}, zip=${report.zipPath ?? 'skipped'})`,
  );
}

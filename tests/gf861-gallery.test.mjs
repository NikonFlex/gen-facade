import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readdirSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import {
  BRIEFS,
  CHECK_LABELS,
  GATE_LABELS,
  METHODS,
  OUTLINE_LABELS,
  TASK_STATUS,
  buildStudioHref,
  classifyTask,
  compareRecommendations,
  decodeStudioHref,
  formatCheckLabel,
  formatDecorLabel,
  formatStyleLabel,
  isValidTrial,
  pickRecommended,
  safeSlug,
} from '../tools/hybrid/gf861/gallery/labels.mjs';
import { buildGallery } from '../tools/hybrid/gf861/gallery/build.mjs';

const REAL_H01_PROJECT = JSON.parse(
  readFileSync('outputs/gf82/series481/source/houses/h01/project.json', 'utf8'),
);
const REAL_H01_PLAN = JSON.parse(
  readFileSync('outputs/gf82/series481/source/houses/h01/plan.json', 'utf8'),
);
const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';

function makeHouse(id = 'gf861-h01', outline = 'wing') {
  const input = structuredClone(REAL_H01_PROJECT.input);
  input.fixed = null;
  input.rooms = structuredClone(REAL_H01_PLAN.zones);
  const project = { ...structuredClone(REAL_H01_PROJECT), input };
  return {
    id,
    outline,
    project,
    plan: structuredClone(REAL_H01_PLAN),
    doors: [[], [], [], [], [], []],
  };
}

function makeProgram(overrides = {}) {
  return {
    style: { id: 5, variant: null },
    profile: 'wide',
    theme: 3,
    colors: {},
    material: 'wood',
    secondary: 'stone',
    finish: 'base',
    bands: [],
    roof: { type: 'gable', form: null },
    deck: 'terrace',
    decor: { items: [37, 98, 110], required: [37], forbid: [5], density: 4, families: {}, overrides: {} },
    composition: 'open',
    rhythm: 'paired',
    order: 'gable',
    ops: [{ room: '1-4', floor: 1, wall: 0, ordinal: 0, op: 'split' }],
    ...overrides,
  };
}

function makeValidTrial(slot, project, overrides = {}) {
  return {
    slot,
    program: makeProgram(overrides.program),
    result: {
      ok: true,
      calls: 2,
      reason: '',
      diagnostics: [],
      project: structuredClone(project),
      lux: { '1-6': 245, '1-4': 160 },
      rays201: { '1-4': 14, '1-6': 42 },
      quality: { score: 88, rhythm: [1, 1], aligned: [1, 1], failRate: 0 },
      applied: [37, 98, 110],
      skipped: [],
      log: [{ code: 37, status: 'applied', note: 'Ок' }],
      hash: '',
      windows: [{ room: '1-4', floor: 1, wall: 0, u: 8.4, width: 1.95, b: 0.95, t: 2.3 }],
    },
    score: 1,
    full: true,
    checks: { livingLux: true, wide: true },
    gates: { living: true, other: true, street: true, aligned: true, rhythm: true, proportions: true },
    light: 245,
    privacy: 14,
    eligible: true,
    ...overrides,
  };
}

function makeFailedTrial(slot, code = 'OP_NO_TARGET', reason = 'Окно не найдено') {
  return {
    slot,
    program: makeProgram(),
    result: {
      ok: false,
      calls: 1,
      reason,
      diagnostics: [{ code, direction: 'Уточните номер окна или выберите другую стену' }],
    },
    score: 0,
    full: false,
    checks: {},
    gates: {},
    light: null,
    privacy: null,
    eligible: false,
  };
}

function buildRunFixture(rootDir) {
  mkdirSync(join(rootDir, 'raw'), { recursive: true });
  const h1 = makeHouse('test-h01', 'wing');
  const h2 = makeHouse('test-h02', 'bar');
  const h3 = makeHouse('test-h03', 'annex');
  const briefs = [
    { id: 'light', text: 'Больше дневного света в гостиной' },
    { id: 'private', text: 'Максимум приватности спален с улицы' },
    { id: 'modern', text: 'Современный минимализм с плоской кровлей' },
    { id: 'classic', text: 'Классика с выраженным декором и карнизами' },
  ];
  writeFileSync(join(rootDir, 'panel.json'), JSON.stringify({ houses: [h1, h2, h3], briefs }));

  const projA = structuredClone(REAL_H01_PROJECT);
  const projB = structuredClone(REAL_H01_PROJECT);
  projB.input.roof = 'shed';
  projB.input.finish = 'entry';
  projB.input.composition = 'open';
  projB.input.rhythm = 'paired';

  // h1: empty portfolio with valid trials first to prove landing prefers expressive h2
  const makeTasks = (houseId) => {
    const tasks = [];
    for (const brief of briefs) {
      for (const method of ['b0', 'random', 'once', 'agent']) {
        if (houseId === 'test-h02' && method === 'agent') {
          const trials = [
            makeValidTrial(1, projA, { light: 260, privacy: 18, score: 1, full: true }),
            makeValidTrial(2, projB, { light: 295, privacy: 30, score: 1, full: true, program: { style: { id: 13, variant: null }, roof: { type: 'shed', form: null }, finish: 'entry', composition: 'balanced', rhythm: 'regular' } }),
            makeValidTrial(3, projA, { light: 210, privacy: 10, score: 0.75, full: false, eligible: true }),
            ...Array.from({ length: 6 }, (_, i) => makeFailedTrial(4 + i, 'GRID_REJECT', 'Не сошлась сетка проёмов')),
          ];
          tasks.push({ brief: brief.id, method, trials, portfolio: [1, 2], front: [1, 2, 3],
            history: [{digit:1, text:'1 увеличить свет'}], choices:[{digits:[1]},{digits:[2,3]}] });
        } else if (houseId === 'test-h02' && method === 'b0') {
          // B0 with 7 slots (not hardcoded 9!)
          const trials = [
            makeValidTrial(1, projA, { light: 180, privacy: 40, score: 0.5, full: false, eligible: true }),
            ...Array.from({ length: 6 }, (_, i) => makeFailedTrial(2 + i, 'B0_SKIP', 'Нет варианта')),
          ];
          tasks.push({ brief: brief.id, method, trials, portfolio: [1], front: [1] });
        } else if (houseId === 'test-h01' && method === 'agent') {
          // Empty portfolio, yet valid trials exist (must NOT become recommended or score > 0!)
          const trials = [
            makeValidTrial(1, projA, { score: 0.5, full: false, eligible: false, checks: { livingLux: false, wide: true } }),
            makeValidTrial(2, projB, { score: 1, full: false, eligible: false, checks: { livingLux: true, wide: true } }),
            ...Array.from({ length: 7 }, (_, i) => makeFailedTrial(3 + i, 'DECOR_CONFLICT', 'Конфликт обязательного декора')),
          ];
          tasks.push({ brief: brief.id, method, trials, portfolio: [], front: [] });
        } else if (houseId === 'test-h03' && method === 'agent') {
          // Single-variant portfolio -> label "Один вариант"
          const trials = [
            makeValidTrial(1, projA, { score: 0.5, full: false, eligible: true, light: 220, privacy: 20 }),
            ...Array.from({ length: 8 }, (_, i) => makeFailedTrial(2 + i, 'OP_NO_TARGET', 'Нет цели')),
          ];
          tasks.push({ brief: brief.id, method, trials, portfolio: [1], front: [1] });
        } else if (houseId === 'test-h01' && method === 'b0') {
          const trials = Array.from({ length: 7 }, (_, i) => makeFailedTrial(1 + i, 'NATIVE_FAIL', 'Штатная сборка отказала'));
          tasks.push({ brief: brief.id, method, trials, portfolio: [], front: [] });
        } else {
          const trials = [
            makeValidTrial(1, projA, { light: 180, privacy: 48, score: 0.5, full: false, eligible: true }),
            ...Array.from({ length: 8 }, (_, i) => makeFailedTrial(2 + i, 'OP_NO_TARGET', 'Нет целевого окна')),
          ];
          tasks.push({ brief: brief.id, method, trials, portfolio: method === 'random' ? [1] : [], front: [1] });
        }
      }
    }
    return { id: houseId, tasks };
  };

  writeFileSync(join(rootDir, 'raw/test-h01.json'), JSON.stringify(makeTasks('test-h01')));
  writeFileSync(join(rootDir, 'raw/test-h02.json'), JSON.stringify(makeTasks('test-h02')));
  writeFileSync(join(rootDir, 'raw/test-h03.json'), JSON.stringify(makeTasks('test-h03')));
  writeFileSync(join(rootDir, 'summary.json'), JSON.stringify({ note: 'test summary', houses: 3 }));
}

function parseGlobalAssignment(jsSource, prefix) {
  assert.ok(jsSource.startsWith(prefix), `Expected prefix ${prefix}`);
  return JSON.parse(jsSource.slice(prefix.length).trim().replace(/;$/, ''));
}

test('outline labels, judge.mjs check/gate Russian labels, and URL helpers match real panel', () => {
  assert.deepEqual(METHODS.map((m) => m.id), ['b0', 'random', 'once', 'agent']);
  assert.deepEqual(BRIEFS.map((b) => b.id), ['light', 'private', 'modern', 'classic']);

  // Real outlines from outputs/gf861/panel.json
  assert.equal(OUTLINE_LABELS.bar, 'Прямоугольник');
  assert.equal(OUTLINE_LABELS.compact, 'Компактный');
  assert.equal(OUTLINE_LABELS.wing, 'Г-образный');
  assert.equal(OUTLINE_LABELS.t, 'Т-образный');
  assert.equal(OUTLINE_LABELS.bay, 'С эркером');
  assert.equal(OUTLINE_LABELS.annex, 'С пристройкой');

  // Exact keys from tools/hybrid/gf861/judge.mjs
  for (const key of [
    'livingLux',
    'wide',
    'privateStreet',
    'privateNeighbours',
    'simpleRoof',
    'modernMaterial',
    'noColumns',
    'pilasters',
    'cornice',
    'classicMaterial',
  ]) {
    assert.ok(CHECK_LABELS[key], `Missing Russian label for judge check: ${key}`);
    assert.match(formatCheckLabel(key), /[А-Яа-яЁё]/);
  }
  for (const gate of ['living', 'other', 'street', 'aligned', 'rhythm', 'proportions']) {
    assert.ok(GATE_LABELS[gate], `Missing Russian label for judge gate: ${gate}`);
  }

  assert.match(formatStyleLabel({ id: 5, variant: null }), /Скандинавский/);
  assert.match(formatStyleLabel({ id: 9, variant: 'Зойберсдорф, кресты во фронтоне' }), /Фахверк/);
  assert.equal(formatStyleLabel(null), 'Штатный стиль');
  assert.match(formatDecorLabel(37), /37/);
  assert.equal(safeSlug('test/..h:01'), 'test-h-01');
  assert.throws(() => safeSlug('..'), /Некорректный идентификатор/);

  const href = buildStudioHref(REAL_H01_PROJECT);
  const decoded = decodeStudioHref(href);
  assert.deepEqual(decoded.yard, REAL_H01_PROJECT.yard);
  assert.deepEqual(decoded.input.fixed, REAL_H01_PROJECT.input.fixed);
});

test('classifyTask, pickRecommended, and compareRecommendations forbid empty-portfolio fallback', () => {
  const proj = REAL_H01_PROJECT;
  const validNonEligible = makeValidTrial(1, proj, { score: 1, eligible: false, full: false });
  const eligibleLow = makeValidTrial(2, proj, { score: 0.5, eligible: true, full: false });
  const eligibleHigh = makeValidTrial(3, proj, { score: 1, eligible: true, full: true });
  const failed = makeFailedTrial(4);

  assert.equal(isValidTrial(validNonEligible), true);
  assert.equal(isValidTrial(failed), false);

  // Empty portfolio: NO recommended fallback!
  const emptyTask = { portfolio: [], front: [], trials: [validNonEligible, failed] };
  assert.equal(classifyTask(emptyTask), TASK_STATUS.VALID_ONLY);
  assert.equal(pickRecommended(emptyTask), null);

  // Single-variant portfolio vs multi-variant portfolio
  const singleTask = { portfolio: [2], front: [2], trials: [eligibleLow, failed] };
  assert.equal(classifyTask(singleTask), TASK_STATUS.SINGLE);
  assert.equal(pickRecommended(singleTask)?.slot, 2);

  const multiTask = { portfolio: [2, 3], front: [2, 3], trials: [eligibleLow, eligibleHigh] };
  assert.equal(classifyTask(multiTask), TASK_STATUS.PORTFOLIO);
  assert.equal(pickRecommended(multiTask)?.slot, 2);

  // Non-empty ALWAYS beats empty, even with lower score
  assert.equal(compareRecommendations(singleTask, emptyTask), true);
  assert.equal(compareRecommendations(emptyTask, singleTask), false);
  assert.equal(compareRecommendations(emptyTask, emptyTask), false);

  // Equal score -> larger portfolio wins
  const singleHigh = { portfolio: [3], front: [3], trials: [eligibleHigh] };
  const pairHigh = { portfolio: [3, 2], front: [3, 2], trials: [eligibleHigh, eligibleLow] };
  assert.equal(compareRecommendations(pairHigh, singleHigh), true);
  assert.equal(compareRecommendations(singleHigh, pairHigh), false);

  // Higher score wins regardless of portfolio size
  const singleOne = { portfolio: [3], front: [3], trials: [eligibleHigh] };
  const pairHalf = { portfolio: [2, 1], front: [2], trials: [eligibleLow, makeValidTrial(1, proj, { score: 0.5, eligible: true })] };
  assert.equal(compareRecommendations(singleOne, pairHalf), true);
  assert.equal(compareRecommendations(pairHalf, singleOne), false);
});

test('buildGallery supports 7-slot B0, empty score=0, landing house priority, hash check, and no 93 copy', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gf861-gallery-test-'));
  try {
    buildRunFixture(tmp);
    const out = buildGallery({ runDir: tmp, studioPath: DEFAULT_STUDIO });
    assert.ok(existsSync(join(out.galleryDir, '.gf861-gallery')));
    assert.ok(existsSync(join(out.galleryDir, 'index.html')));
    assert.ok(existsSync(out.zipPath));

    const indexHtml = readFileSync(join(out.galleryDir, 'index.html'), 'utf8');
    assert.doesNotMatch(indexHtml, /type\s*=\s*["']module["']/i);
    assert.doesNotMatch(indexHtml, /https?:\/\//i);
    assert.doesNotMatch(indexHtml, /\b93\b/, 'UI must not hardcode calibration count 93');
    assert.doesNotMatch(indexHtml, /Все 9 попыток/, 'Must not hardcode 9 attempts');

    const viewJs = readFileSync(join(out.galleryDir, 'view.js'), 'utf8');
    assert.doesNotMatch(viewJs, /\bfetch\s*\(/);
    assert.doesNotMatch(viewJs, /https?:\/\//i);
    assert.doesNotMatch(viewJs, /\b93\b/);

    const indexData = parseGlobalAssignment(
      readFileSync(join(out.galleryDir, 'gallery-index.js'), 'utf8'),
      'globalThis.GF861_INDEX = ',
    );
    assert.equal(indexData.houses.length, 3);
    assert.equal(indexData.defaultHouseId, 'test-h02', 'Must land on expressive house with >=2 diverse agent facades');

    const h1Idx = indexData.houses.find((h) => h.id === 'test-h01');
    const h2Idx = indexData.houses.find((h) => h.id === 'test-h02');
    const h3Idx = indexData.houses.find((h) => h.id === 'test-h03');

    const chunk = readFileSync(join(out.galleryDir, h2Idx.dataFile), 'utf8');
    const detail = JSON.parse(chunk.slice(chunk.indexOf(', ') + 2, chunk.lastIndexOf(');')));
    const actual = detail.tasks.light.agent;
    assert.deepEqual(actual.rounds, [[1],[2,3]]);
    assert.equal(actual.feedback, '1 увеличить свет');
    const floors = actual.trials[0].svgViews.floors;
    assert.equal(floors.length, REAL_H01_PLAN.floors.length);
    for(const file of floors) assert.match(readFileSync(join(out.galleryDir, file),'utf8'), /Спальня/);

    // Empty portfolio: score=0, NO recommendedSlot, NO previewSvg, agent loses to random!
    assert.equal(h1Idx.tasks.light.agent.status, TASK_STATUS.VALID_ONLY);
    assert.equal(h1Idx.tasks.light.agent.bestScore, 0);
    assert.equal(h1Idx.tasks.light.agent.recommendedSlot, null);
    assert.equal(h1Idx.tasks.light.agent.previewSheetSvg, null);
    assert.equal(h1Idx.tasks.light.agent.agentBeatsRandom, false);
    assert.equal(h1Idx.tasks.light.b0.totalTrials, 7);

    // Multi portfolio: beats 7-slot B0 & random
    assert.equal(h2Idx.tasks.light.agent.status, TASK_STATUS.PORTFOLIO);
    assert.equal(h2Idx.tasks.light.agent.agentBeatsRandom, true);
    assert.equal(h2Idx.tasks.light.agent.agentBeatsB0, true);
    assert.equal(h2Idx.tasks.light.b0.totalTrials, 7);

    // Single variant portfolio
    assert.equal(h3Idx.tasks.light.agent.status, TASK_STATUS.SINGLE);
    assert.equal(h3Idx.tasks.light.agent.portfolioCount, 1);

    // Deduplicated SVG count (only 2 distinct projects)
    const sheets = readdirSync(join(out.galleryDir, 'svg')).filter((f) => f.endsWith('-sheet.svg'));
    assert.equal(sheets.length, 2);

    // Safe repeat rebuild into marked gallery dir succeeds cleanly
    const second = buildGallery({ runDir: tmp, outDir: out.galleryDir, studioPath: DEFAULT_STUDIO });
    assert.equal(second.houses, 3);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('buildGallery refuses to wipe an arbitrary non-empty non-gallery --out directory', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gf861-safe-out-'));
  try {
    buildRunFixture(tmp);
    const foreignDir = join(tmp, 'important-data');
    mkdirSync(foreignDir, { recursive: true });
    writeFileSync(join(foreignDir, 'notes.txt'), 'keep me safe');
    assert.throws(
      () => buildGallery({ runDir: tmp, outDir: foreignDir, studioPath: DEFAULT_STUDIO }),
      /не похож на каталог галереи|непустой/i,
    );
    assert.equal(readFileSync(join(foreignDir, 'notes.txt'), 'utf8'), 'keep me safe');
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('buildGallery rejects missing or invalid studio bundle explicitly', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gf861-bad-studio-'));
  try {
    buildRunFixture(tmp);
    const badStudio = join(tmp, 'fake-studio.html');
    writeFileSync(badStudio, '<html><body>no hash loader</body></html>');
    assert.throws(() => buildGallery({ runDir: tmp, studioPath: join(tmp, 'missing.html') }), /Studio 3\.7/);
    assert.throws(() => buildGallery({ runDir: tmp, studioPath: badStudio }), /gf25=/);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('portable.py rejects symlinks inside gallery directory', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gf861-zip-sec-'));
  try {
    const gallery = join(tmp, 'gallery');
    mkdirSync(join(gallery, 'svg'), { recursive: true });
    mkdirSync(join(gallery, 'data/houses'), { recursive: true });
    mkdirSync(join(gallery, 'studio'), { recursive: true });
    writeFileSync(join(gallery, 'index.html'), '<a id="download-zip" href="GF861.zip">ZIP</a><script src="gallery-index.js"></script><script src="view.js"></script>');
    writeFileSync(join(gallery, 'style.css'), '');
    writeFileSync(join(gallery, 'view.js'), '');
    writeFileSync(join(gallery, 'gallery-index.js'), 'globalThis.GF861_INDEX = {"houses":[]};');
    writeFileSync(join(gallery, 'studio/index.html'), 'gf25=');
    const outside = join(tmp, 'secret.svg');
    writeFileSync(outside, '<svg/>');
    symlinkSync(outside, join(gallery, 'svg/evil.svg'));
    assert.throws(() => {
      execFileSync('python3', ['tools/hybrid/gf861/gallery/portable.py', gallery, join(tmp, 'out.zip')], { stdio: 'pipe' });
    });
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

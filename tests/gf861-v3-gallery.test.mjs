import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import {
  V3_METHODS,
  chooseInterestingHouseId,
  computeDatasetSummary,
  enrichV3HouseDetail,
} from '../tools/hybrid/gf861/v3/gallery/metrics.mjs';
import { buildV3Gallery } from '../tools/hybrid/gf861/v3/gallery/build.mjs';

const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';
const V2_PANEL = JSON.parse(readFileSync('outputs/gf861-v2/panel.json', 'utf8'));
const REAL_Q01 = JSON.parse(readFileSync('outputs/gf861-v2/raw/q01.json', 'utf8'));
const HOUSE_Q01 = V2_PANEL.houses.find((h) => h.id === 'q01');
const HOUSE_Q03 = V2_PANEL.houses.find((h) => h.id === 'q03');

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
    ops: [{ room: '1-1', floor: 1, wall: 0, ordinal: 0, op: 'split' }],
    ...overrides,
  };
}

function makeTrial(slot, project, overrides = {}) {
  const ok = overrides.ok !== false;
  const niche = overrides.niche ?? ((slot - 1) % 9);
  if (!ok) {
    return {
      slot,
      round: overrides.round ?? Math.ceil(slot / 3),
      niche,
      program: overrides.program ?? makeProgram(),
      dsl: overrides.dsl ?? '{ invalid json',
      patch: overrides.patch ?? null,
      passport: overrides.passport ?? null,
      result: {
        ok: false,
        calls: 1,
        reason: overrides.reason ?? 'Отказ компиляции',
        diagnostics: overrides.diagnostics ?? [{ code: 'JSON_INVALID', direction: 'Исправьте JSON' }],
      },
      score: 0,
      full: false,
      eligible: false,
      checks: {},
      gates: {},
      light: null,
      privacy: null,
    };
  }
  return {
    slot,
    round: overrides.round ?? Math.ceil(slot / 3),
    niche,
    program: overrides.program ?? makeProgram(),
    dsl: overrides.dsl ?? { style: { id: 5, variant: null }, roof: { type: 'gable', form: null }, finish: 'base' },
    patch: overrides.patch ?? null,
    passport: overrides.passport ?? { slot, ok: true, eligible: overrides.eligible !== false, gates: { living: true }, failedChecks: [] },
    result: {
      ok: true,
      calls: overrides.calls ?? 2,
      reason: '',
      diagnostics: [],
      project: structuredClone(project),
      lux: { '1-1': overrides.light ?? 260 },
      rays201: { '1-1': overrides.privacy ?? 16 },
      quality: { score: 88, aligned: [1, 1], rhythm: [1, 1], failRate: 0 },
      applied: [37, 98, 110],
      skipped: [],
      log: [],
      hash: '',
      windows: [{ room: '1-1', floor: 1, wall: 0, u: 1.5, width: 1.8, b: 0.9, t: 2.3 }],
    },
    score: overrides.score ?? 1,
    full: overrides.full ?? true,
    eligible: overrides.eligible ?? true,
    checks: overrides.checks ?? { livingLux: true, wide: true },
    gates: overrides.gates ?? { living: true, other: true, street: true, aligned: true, rhythm: true, proportions: true },
    light: overrides.light ?? 260,
    privacy: overrides.privacy ?? 16,
  };
}

function makeV3RunFixture(rootDir) {
  mkdirSync(join(rootDir, 'raw'), { recursive: true });
  const houses = [HOUSE_Q01, HOUSE_Q03];
  writeFileSync(join(rootDir, 'panel.json'), JSON.stringify({ houses, briefs: V2_PANEL.briefs }));

  for (const house of houses) {
    const baseProj = structuredClone(house.project);
    baseProj.input.fixed = null;
    baseProj.input.roof = 'flat';
    const gableProj = structuredClone(baseProj);
    gableProj.input.roof = 'gable';
    gableProj.input.finish = 'base';
    const shedProj = structuredClone(baseProj);
    shedProj.input.roof = 'shed';
    shedProj.input.finish = 'entry';

    const tasks = [];
    for (const brief of V2_PANEL.briefs) {
      for (const method of ['a', 'b', 'c', 'full', 'oracle']) {
        const intent = [brief.id, 'balanced', 'gable', 'base', 'wood', 'paired', method];
        if (house.id === 'q03' && (method === 'full' || method === 'oracle')) {
          const trials = [
            makeTrial(1, baseProj, { round: 1, niche: 0, light: 210, privacy: 28, score: 0.5, full: false, checks: { livingLux: false, wide: true } }),
            makeTrial(2, gableProj, { round: 1, niche: 4, light: 278, privacy: 16, score: 1, full: true }),
            makeTrial(3, baseProj, { ok: false, round: 1, niche: 8 }),
            makeTrial(4, gableProj, { round: 2, niche: 5, light: 294, privacy: 12, score: 1, full: true, patch: { base: 1, changes: { roof: { type: 'gable' } } } }),
            makeTrial(5, shedProj, { round: 2, niche: 2, light: 245, privacy: 8, score: method === 'oracle' ? 1 : 0.5, full: method === 'oracle', patch: { base: 2, changes: { roof: { type: 'shed' } } } }),
            makeTrial(6, baseProj, { ok: false, round: 2, niche: 7, reason: 'Отказ сетки', diagnostics: [{ code: 'GRID_REJECT', direction: 'Сузить окно' }] }),
            makeTrial(7, shedProj, { round: 3, niche: 1, light: 265, privacy: 6, score: 1, full: true, patch: { base: 4, changes: { finish: 'entry' } } }),
            makeTrial(8, gableProj, { round: 3, niche: 6, light: 305, privacy: 15, score: 1, full: true, patch: { base: 4, changes: { composition: 'open' } } }),
            makeTrial(9, baseProj, { ok: false, round: 3, niche: 3, dsl: '{bad json' }),
          ];
          tasks.push({ brief: brief.id, method, intent, trials, portfolio: [4, 7, 8], front: [4, 7, 8, 2] });
        } else if (method === 'c') {
          const trials = [
            makeTrial(1, baseProj, { round: 1, niche: 0, light: 220, privacy: 24, score: 0.5, full: false, eligible: true }),
            makeTrial(2, gableProj, { round: 1, niche: 4, light: 265, privacy: 18, score: 1, full: true }),
            ...Array.from({ length: 7 }, (_, i) => makeTrial(3 + i, baseProj, { ok: false, round: Math.ceil((3 + i) / 3), niche: (i + 2) % 9, reason: 'Отказ', diagnostics: [{ code: 'OP_FAIL', direction: 'Сменить стену' }] })),
          ];
          tasks.push({ brief: brief.id, method, intent, trials, portfolio: [2, 1], front: [2, 1] });
        } else if (method === 'b') {
          const trials = [
            makeTrial(1, baseProj, { round: 1, niche: 0, light: 205, privacy: 30, score: 0.5, full: false, eligible: true }),
            ...Array.from({ length: 8 }, (_, i) => makeTrial(2 + i, baseProj, { ok: false, round: Math.ceil((2 + i) / 3), niche: (i + 1) % 9 })),
          ];
          tasks.push({ brief: brief.id, method, intent, trials, portfolio: [1], front: [1] });
        } else {
          // method 'a' or q01 full/oracle with empty portfolio
          const trials = [
            makeTrial(1, baseProj, { round: 1, niche: 0, light: 180, privacy: 42, score: 0.5, full: false, eligible: false }),
            ...Array.from({ length: 8 }, (_, i) => makeTrial(2 + i, baseProj, { ok: false, round: Math.ceil((2 + i) / 3), niche: (i + 1) % 9 })),
          ];
          tasks.push({ brief: brief.id, method, intent, trials, portfolio: [], front: [] });
        }
      }
    }
    writeFileSync(join(rootDir, `raw/${house.id}.json`), JSON.stringify({ id: house.id, graph: REAL_Q01.graph, tasks }));
  }
}

function parseGlobal(jsSource, prefix) {
  assert.ok(jsSource.startsWith(prefix), `Expected prefix ${prefix}`);
  return JSON.parse(jsSource.slice(prefix.length).trim().replace(/;$/, ''));
}

test('V3_METHODS defines 5 ablation modes and computeDatasetSummary computes all 4 indicators from raw', () => {
  assert.deepEqual(V3_METHODS.map((m) => m.id), ['a', 'b', 'c', 'full', 'oracle']);
  const houses = [
    {
      id: 'q01',
      tasks: {
        light: {
          a: { status: 'valid_only', totalTrials: 9, validCount: 1, eligibleCount: 0, fullCount: 0, portfolioCount: 0, bestScore: 0, uniqueValidNiches: [0], uniquePortfolioNiches: [], firstFullSlot: null, agentBeatsPrev: false },
          b: { status: 'single', totalTrials: 9, validCount: 2, eligibleCount: 1, fullCount: 0, portfolioCount: 1, bestScore: 0.5, uniqueValidNiches: [0, 2], uniquePortfolioNiches: [2], firstFullSlot: null, agentBeatsPrev: true },
          c: { status: 'portfolio', totalTrials: 9, validCount: 3, eligibleCount: 2, fullCount: 1, portfolioCount: 2, bestScore: 1, uniqueValidNiches: [0, 2, 4], uniquePortfolioNiches: [2, 4], firstFullSlot: 3, agentBeatsPrev: true },
          full: { status: 'portfolio', totalTrials: 9, validCount: 5, eligibleCount: 4, fullCount: 3, portfolioCount: 3, bestScore: 1, uniqueValidNiches: [0, 1, 2, 4, 6], uniquePortfolioNiches: [1, 4, 6], firstFullSlot: 2, agentBeatsPrev: true },
          oracle: { status: 'portfolio', totalTrials: 9, validCount: 6, eligibleCount: 5, fullCount: 4, portfolioCount: 3, bestScore: 1, uniqueValidNiches: [0, 1, 2, 4, 5, 6], uniquePortfolioNiches: [1, 4, 6], firstFullSlot: 1, agentBeatsPrev: false },
        },
      },
    },
  ];
  const summary = computeDatasetSummary(houses, ['light']);
  assert.equal(summary.methods.full.portfolioGe2Rate, 1);
  assert.equal(summary.methods.a.portfolioGe2Rate, 0);
  assert.equal(summary.methods.full.avgPortfolioNiches, 3);
  assert.ok(summary.ablationDeltas.fullVsA.deltaValidRate > 0);
  assert.ok(summary.ablationDeltas.fullVsA.deltaBriefScore > 0);
  assert.ok(summary.ablationDeltas.fullVsA.deltaPortfolioNiches > 0);
  assert.equal(chooseInterestingHouseId(houses, ['light']), 'q01');
});

test('buildV3Gallery builds /v3/ gallery with 5 modes, niches 0..8, intent[7], ablation summary, links, and offline ZIP', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gf861-v3-gal-'));
  try {
    makeV3RunFixture(tmp);
    writeFileSync(join(tmp,'summary.json'), JSON.stringify({estimates:{full:{joint:[.5,.25,.75]}},totals:{full:{torch:480}}}));
    const out = buildV3Gallery({ runDir: tmp, studioPath: DEFAULT_STUDIO });
    assert.ok(existsSync(join(out.galleryDir, 'index.html')));
    assert.ok(existsSync(out.zipPath));
    assert.ok(out.zipPath.endsWith('GF861-v3.zip'));

    const html = readFileSync(join(out.galleryDir, 'index.html'), 'utf8');
    assert.match(html, /id="v2-switch-link"[^>]*href="\.\.\/v2\/"/);
    assert.match(html, /id="pitch-switch-link"[^>]*href="\.\.\/pitch\/"/);
    assert.doesNotMatch(html, /type\s*=\s*["']module["']/i);
    assert.doesNotMatch(html, /https?:\/\//i);

    const viewJs = readFileSync(join(out.galleryDir, 'view.js'), 'utf8');
    assert.doesNotMatch(viewJs, /\bfetch\s*\(/);
    assert.doesNotMatch(viewJs, /https?:\/\//i);

    const idx = parseGlobal(readFileSync(join(out.galleryDir, 'gallery-index.js'), 'utf8'), 'globalThis.GF861_V3_INDEX = ');
    assert.equal(idx.version, 'v0.3');
    assert.deepEqual(idx.experiment.estimates.full.joint, [.5,.25,.75]);
    assert.equal(idx.experiment.totals.full.torch,480);
    assert.match(viewJs,/URLSearchParams/);
    assert.match(viewJs,/Пилястры запрещены/);
    assert.deepEqual(idx.methods.map((m) => m.id), ['a', 'b', 'c', 'full', 'oracle']);
    assert.equal(idx.defaultHouseId, 'q03', 'Must pick interesting house where full has >=2 diverse facades');
    assert.equal(idx.computedSummary.methods.full.portfolioGe2Count > 0, true);
    assert.ok(idx.computedSummary.ablationDeltas.fullVsA.deltaBriefScore > 0);
    assert.equal(idx.houses.find((h) => h.id === 'q03').tasks.light.full.intentCount, 7);

    // Inspect lazy house chunk
    let loaded = null;
    globalThis.GF861_V3_RECEIVE_HOUSE = (id, payload) => {
      loaded = { id, payload };
    };
    const chunk = readFileSync(join(out.galleryDir, idx.houses.find((h) => h.id === 'q03').dataFile), 'utf8');
    new Function(chunk)();
    delete globalThis.GF861_V3_RECEIVE_HOUSE;

    assert.equal(loaded.id, 'q03');
    const fullTask = loaded.payload.tasks.light.full;
    assert.equal(fullTask.intent.length, 7);
    assert.equal(fullTask.nicheGrid.length, 9);
    assert.equal(fullTask.trials[3].niche, 5);
    assert.ok(fullTask.trials[3].patchEffect);
    assert.equal(fullTask.trials[8].invalidJson, true);
    assert.ok(loaded.payload.graph && Array.isArray(loaded.payload.graph.rooms));

    // Verify offline ZIP strips #download-zip, #v2-switch-link, #pitch-switch-link
    const unpacked = join(tmp, 'unpacked');
    mkdirSync(unpacked);
    execFileSync('python3', [
      '-c',
      'import sys, zipfile; z=zipfile.ZipFile(sys.argv[1]); z.extractall(sys.argv[2])',
      out.zipPath,
      unpacked,
    ]);
    const zipHtml = readFileSync(join(unpacked, 'index.html'), 'utf8');
    assert.doesNotMatch(zipHtml, /id="download-zip"/);
    assert.doesNotMatch(zipHtml, /id="v2-switch-link"/);
    assert.doesNotMatch(zipHtml, /id="pitch-switch-link"/);
    assert.ok(existsSync(join(unpacked, 'studio/index.html')));
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('enrichV3HouseDetail validates niche bounds 0..8 and preserves task intent', () => {
  const detail = { id: 'q01', tasks: { light: { full: { trials: [{ slot: 1, result: { ok: false, diagnostics: [] } }] } } } };
  const raw = {
    graph: { rooms: [], walls: [] },
    tasks: [{ brief: 'light', method: 'full', intent: ['1', '2', '3', '4', '5', '6', '7'], trials: [{ slot: 1, niche: 4, round: 1, result: { ok: false, diagnostics: [] } }] }],
  };
  enrichV3HouseDetail(detail, raw, { light: { full: {} } });
  assert.equal(detail.tasks.light.full.intent.length, 7);
  assert.equal(detail.tasks.light.full.trials[0].niche, 4);
  assert.equal(detail.tasks.light.full.nicheGrid[4].slots.length, 1);
});

test('pack_zip.py rejects symlinks inside gallery directory', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gf861-v3-sec-'));
  try {
    const gallery = join(tmp, 'gallery');
    mkdirSync(join(gallery, 'svg'), { recursive: true });
    mkdirSync(join(gallery, 'studio'), { recursive: true });
    writeFileSync(join(gallery, 'index.html'), '<a id="download-zip">Z</a><a id="v2-switch-link">V2</a><a id="pitch-switch-link">P</a>');
    writeFileSync(join(gallery, 'style.css'), '');
    writeFileSync(join(gallery, 'view.js'), '');
    writeFileSync(join(gallery, 'gallery-index.js'), 'globalThis.GF861_V3_INDEX = {};');
    writeFileSync(join(gallery, 'studio/index.html'), 'gf25=');
    const outside = join(tmp, 'outside.svg');
    writeFileSync(outside, '<svg/>');
    symlinkSync(outside, join(gallery, 'svg/bad.svg'));
    assert.throws(() => {
      execFileSync('python3', ['tools/hybrid/gf861/v3/gallery/pack_zip.py', gallery, join(tmp, 'out.zip')], { stdio: 'pipe' });
    });
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

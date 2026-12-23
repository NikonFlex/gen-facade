import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { buildV2Gallery } from '../tools/hybrid/gf861/v2/gallery/build.mjs';
import { computePatchEffect, summarizeRounds } from '../tools/hybrid/gf861/v2/gallery/postprocess.mjs';

const DEFAULT_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';
const REAL_PANEL = JSON.parse(readFileSync('outputs/gf861/panel.json', 'utf8'));
const HOUSE_P03 = REAL_PANEL.houses.find((h) => h.id === 'p03');
const HOUSE_P12 = REAL_PANEL.houses.find((h) => h.id === 'p12');

function makeSampleGraph(house) {
  const walls = house.plan.pts.map(([x, y], i) => {
    const [nx, ny] = house.plan.pts[(i + 1) % house.plan.pts.length];
    const len = Number(Math.hypot(nx - x, ny - y).toFixed(2));
    return {
      wall: i,
      length: len,
      start: [x, y],
      end: [nx, ny],
      orientation: i === 0 ? 'street' : i % 2 === 0 ? 'garden' : 'side',
      neighbours: i === 1 ? ['B'] : [],
    };
  });
  const rooms = (house.plan.floors[0]?.rooms ?? []).map((r, idx) => ({
    id: r.id,
    floor: 1,
    type: r.use,
    area: Number((r.area ?? 12).toFixed(2)),
    center: r.center ?? [0, 0],
    box: r.box ?? [0, 0, 1, 1],
    walls: [
      {
        wall: idx % walls.length,
        from: 0,
        to: 3.2,
        length: 3.2,
        orientation: idx === 0 ? 'street' : 'garden',
        neighbours: idx === 1 ? ['B'] : [],
        windows: [{ ordinal: 0, u: 1.6, width: 1.5, b: 0.9, t: 2.3 }],
      },
    ],
  }));
  return {
    rooms,
    walls,
    neighbours: house.project.input.neighbours ?? [],
    doors: house.doors ?? [],
    baseline: { light: 190, privacy: 38, score: 0.5 },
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
    ops: [{ room: '1-1', floor: 1, wall: 0, ordinal: 0, op: 'split' }],
    ...overrides,
  };
}

function makeTrial(slot, project, overrides = {}) {
  const ok = overrides.ok !== false;
  if (!ok) {
    return {
      slot,
      round: overrides.round ?? Math.ceil(slot / 3),
      program: overrides.program ?? makeProgram(),
      dsl: overrides.dsl ?? '{ invalid json',
      patch: overrides.patch ?? null,
      passport: overrides.passport ?? null,
      result: {
        ok: false,
        calls: 0,
        reason: overrides.reason ?? 'Невалидный JSON от Teacher',
        diagnostics: overrides.diagnostics ?? [{ code: 'JSON_INVALID', direction: 'Верните валидный объект JSON по схеме DSL' }],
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
    program: overrides.program ?? makeProgram(),
    dsl: overrides.dsl ?? {
      style: { id: 5, variant: null },
      roof: { type: 'gable', form: null },
      finish: 'base',
      ops: [{ room: '1-1', op: 'split' }],
    },
    patch: overrides.patch ?? null,
    passport: overrides.passport ?? {
      '1-1': { use: 'kitchen', light: 210, privacy: 12, walls: [0] },
      '1-6': { use: 'living', light: overrides.light ?? 265, privacy: overrides.privacy ?? 18, walls: [3, 4] },
    },
    result: {
      ok: true,
      calls: 2,
      reason: '',
      diagnostics: [],
      project: structuredClone(project),
      lux: { '1-6': overrides.light ?? 265 },
      rays201: { '1-4': overrides.privacy ?? 18 },
      quality: { score: 90, aligned: [1, 1], rhythm: [1, 1], failRate: 0 },
      applied: [37, 98, 110],
      skipped: [],
      log: [],
      hash: '',
      windows: [{ room: '1-1', floor: 1, wall: 0, u: 1.6, width: 1.8, b: 0.9, t: 2.3 }],
    },
    score: overrides.score ?? 1,
    full: overrides.full ?? true,
    eligible: overrides.eligible ?? true,
    checks: overrides.checks ?? { livingLux: true, wide: true },
    gates: overrides.gates ?? { living: true, other: true, street: true, aligned: true, rhythm: true, proportions: true },
    light: overrides.light ?? 265,
    privacy: overrides.privacy ?? 18,
  };
}

function createV2RunFixture(rootDir, { allZeroPortfolio = false } = {}) {
  mkdirSync(join(rootDir, 'raw'), { recursive: true });
  const briefs = REAL_PANEL.briefs;
  const houses = [HOUSE_P03, HOUSE_P12];
  writeFileSync(join(rootDir, 'panel.json'), JSON.stringify({ houses, briefs }));

  for (const house of houses) {
    const projA = structuredClone(house.project);
    projA.input.fixed = null;
    projA.input.roof = 'flat';
    const projB = structuredClone(projA);
    projB.input.roof = 'gable';
    projB.input.finish = 'base';

    const tasks = [];
    for (const brief of briefs) {
      for (const method of ['b0', 'random', 'once', 'agent']) {
        if (method === 'agent') {
          const t1 = makeTrial(1, projA, { round: 1, light: 210, privacy: 28, score: 0.5, full: false, eligible: !allZeroPortfolio, checks: { livingLux: false, wide: true } });
          const t2 = makeTrial(2, projB, { round: 1, light: 235, privacy: 24, score: 0.5, full: false, eligible: !allZeroPortfolio, checks: { livingLux: false, wide: true } });
          const t3 = makeTrial(3, projA, { ok: false, round: 1, dsl: '{broken json' });
          const t4 = makeTrial(4, projB, { round: 2, light: 278, privacy: 16, score: 1, full: true, eligible: !allZeroPortfolio, patch: { base: 1, changes: { roof: { type: 'gable' }, composition: 'open' } }, checks: { livingLux: true, wide: true } });
          const t5 = makeTrial(5, projB, { round: 2, light: 242, privacy: 31, score: 0.5, full: false, eligible: !allZeroPortfolio, patch: { base: 2, changes: { finish: 'entry' } }, checks: { livingLux: false, wide: true } });
          const t6 = makeTrial(6, projA, { ok: false, round: 2, reason: 'Операция не нашла окно', diagnostics: [{ code: 'OP_NO_TARGET', direction: 'Выберите другой ordinal' }], patch: { base: 1, changes: { ops: [] } } });
          const t7 = makeTrial(7, projB, { round: 3, light: 295, privacy: 12, score: 1, full: true, eligible: !allZeroPortfolio, patch: { base: 4, changes: { rhythm: 'paired' } }, checks: { livingLux: true, wide: true } });
          const t8 = makeTrial(8, projA, { round: 3, light: 260, privacy: 9, score: 1, full: true, eligible: !allZeroPortfolio, patch: { base: 4, changes: { composition: 'balanced' } }, checks: { livingLux: true, wide: true } });
          const t9 = makeTrial(9, projA, { ok: false, round: 3, dsl: 'not-json-at-all' });
          const trials = [t1, t2, t3, t4, t5, t6, t7, t8, t9];
          tasks.push({
            brief: brief.id,
            method,
            trials,
            portfolio: allZeroPortfolio ? [] : [7, 8],
            front: allZeroPortfolio ? [] : [7, 8, 4],
          });
        } else {
          const t1 = makeTrial(1, projA, { round: 1, light: 185, privacy: 42, score: 0.5, full: false, eligible: !allZeroPortfolio, checks: { livingLux: false, wide: true } });
          const count = method === 'b0' ? 7 : 9;
          const rest = Array.from({ length: count - 1 }, (_, i) => makeTrial(2 + i, projA, { ok: false, round: Math.ceil((2 + i) / 3), reason: 'Отказ', diagnostics: [{ code: 'GRID_REJECT', direction: 'Скорректируйте ширину' }] }));
          tasks.push({ brief: brief.id, method, trials: [t1, ...rest], portfolio: allZeroPortfolio ? [] : [1], front: allZeroPortfolio ? [] : [1] });
        }
      }
    }
    writeFileSync(join(rootDir, `raw/${house.id}.json`), JSON.stringify({ id: house.id, graph: makeSampleGraph(house), tasks }));
  }
  writeFileSync(join(rootDir, 'summary.json'), JSON.stringify({ version: 'v0.2', teacher: 'Teacher', houses: 2 }));
}

function parseGlobalAssignment(jsSource, prefix) {
  assert.ok(jsSource.startsWith(prefix), `Expected prefix ${prefix}`);
  return JSON.parse(jsSource.slice(prefix.length).trim().replace(/;$/, ''));
}

test('computePatchEffect and summarizeRounds capture before→patch→after red/green deltas', () => {
  const base = makeTrial(1, HOUSE_P03.project, { round: 1, light: 210, privacy: 28, score: 0.5, eligible: true, checks: { livingLux: false, wide: true } });
  const after = makeTrial(4, HOUSE_P03.project, {
    round: 2,
    light: 278,
    privacy: 16,
    score: 1,
    eligible: true,
    patch: { base: 1, changes: { roof: { type: 'gable' } } },
    checks: { livingLux: true, wide: true },
  });
  const bad = makeTrial(6, HOUSE_P03.project, { ok: false, round: 2, patch: { base: 1, changes: { ops: [] } } });

  const effect = computePatchEffect(after, new Map([[1, base]]));
  assert.equal(effect.baseSlot, 1);
  assert.equal(effect.deltaLight, 68);
  assert.equal(effect.deltaPrivacy, -12);
  assert.equal(effect.deltaScore, 0.5);
  assert.deepEqual(effect.gainedChecks, ['livingLux']);
  assert.deepEqual(effect.lostChecks, []);
  assert.equal(effect.improved, true);

  const badEffect = computePatchEffect(bad, new Map([[1, base]]));
  assert.equal(badEffect.baseSlot, 1);
  assert.equal(badEffect.afterOk, false);
  assert.equal(badEffect.improved, false);

  const rounds = summarizeRounds([base, after, bad]);
  assert.equal(rounds.length, 2);
  assert.equal(rounds[0].round, 1);
  assert.equal(rounds[1].round, 2);
  assert.equal(rounds[1].patchedCount, 2);
  assert.equal(rounds[1].invalidJsonCount, 1);
});

test('buildV2Gallery reuses v0.1 build, enriches graph/dsl/patch/passport, swaps header/ZIP links, bans legacy copy', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gf861-v2-gallery-'));
  try {
    createV2RunFixture(tmp);
    const out = buildV2Gallery({ runDir: tmp, studioPath: DEFAULT_STUDIO });
    assert.ok(existsSync(join(out.galleryDir, 'index.html')));
    assert.ok(existsSync(out.zipPath));
    assert.ok(out.zipPath.endsWith('GF861.zip'));

    const indexHtml = readFileSync(join(out.galleryDir, 'index.html'), 'utf8');
    assert.match(indexHtml, /id="v1-switch-link"[^>]*href="\.\.\/index\.html"/);
    assert.match(indexHtml, /Teacher/);
    assert.doesNotMatch(indexHtml, /Qwen/i, 'v0.2 UI must call teacher Teacher, not Qwen');
    assert.doesNotMatch(indexHtml, /выбор цифр|цифровое меню|raw\.menu/i, 'No legacy digits/menu copy');
    assert.doesNotMatch(indexHtml, /type\s*=\s*["']module["']/i);
    assert.doesNotMatch(indexHtml, /https?:\/\//i);

    const viewJs = readFileSync(join(out.galleryDir, 'view.js'), 'utf8');
    assert.doesNotMatch(viewJs, /Qwen/i);
    assert.doesNotMatch(viewJs, /\bfetch\s*\(/);
    assert.doesNotMatch(viewJs, /выбор цифр|цифровое меню/i);

    const indexData = parseGlobalAssignment(
      readFileSync(join(out.galleryDir, 'gallery-index.js'), 'utf8'),
      'globalThis.GF861_INDEX = ',
    );
    assert.equal(indexData.version, 'v0.2');
    assert.equal(indexData.teacher, 'Teacher');
    assert.equal(indexData.houses.length, 2);
    assert.equal(indexData.houses[0].hasGraph, true);
    assert.ok(indexData.houses[0].tasks.light.agent.invalidJsonCount >= 1);
    assert.ok(indexData.houses[0].tasks.light.agent.patchCount >= 4);

    // Inspect enriched lazy house chunk
    let loaded = null;
    globalThis.GF861_RECEIVE_HOUSE = (id, payload) => {
      loaded = { id, payload };
    };
    const houseJs = readFileSync(join(out.galleryDir, indexData.houses[1].dataFile), 'utf8');
    new Function(houseJs)();
    delete globalThis.GF861_RECEIVE_HOUSE;

    assert.equal(loaded.id, 'p12');
    assert.ok(loaded.payload.graph && Array.isArray(loaded.payload.graph.rooms));
    assert.ok(Array.isArray(loaded.payload.graph.walls));
    const agentTask = loaded.payload.tasks.light.agent;
    assert.equal(agentTask.trials.length, 9);
    assert.equal(agentTask.rounds, undefined, 'Legacy choices/rounds digits array must be removed');
    assert.equal(agentTask.directions, undefined, 'Legacy menu directions must be removed');
    assert.equal(agentTask.roundSummary.length, 3);
    assert.ok(agentTask.trials[3].patch && agentTask.trials[3].patch.base === 1);
    assert.ok(agentTask.trials[3].patchEffect && agentTask.trials[3].patchEffect.deltaLight === 68);
    assert.ok(agentTask.trials[3].passport && agentTask.trials[3].passport['1-6']);
    assert.equal(agentTask.trials[2].invalidJson, true);
    assert.equal(agentTask.trials[2].dsl, '{broken json');
    assert.ok(agentTask.vsBaselines.random && agentTask.vsBaselines.once && agentTask.vsBaselines.b0);

    // ZIP postprocessing must strip BOTH #download-zip AND #v1-switch-link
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
    assert.doesNotMatch(zipHtml, /id="v1-switch-link"/);
    assert.ok(existsSync(join(unpacked, 'studio/index.html')));
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('buildV2Gallery handles zero-portfolio runs cleanly with valid landing house', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'gf861-v2-zero-'));
  try {
    createV2RunFixture(tmp, { allZeroPortfolio: true });
    const out = buildV2Gallery({ runDir: tmp, studioPath: DEFAULT_STUDIO });
    const indexData = parseGlobalAssignment(
      readFileSync(join(out.galleryDir, 'gallery-index.js'), 'utf8'),
      'globalThis.GF861_INDEX = ',
    );
    assert.equal(indexData.kpis.agentPortfolioTasks, 0);
    assert.equal(indexData.kpis.agentSingleTasks, 0);
    assert.ok(indexData.defaultHouseId, 'defaultHouseId must still be populated on zero-portfolio runs');
    assert.equal(indexData.zeroPortfolios, true);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('real-run controls expose deep links, house-level intervals and visible patch geometry',()=>{
 const path='tools/hybrid/gf861/v2/gallery/';
 const html=readFileSync(path+'index.html','utf8'),js=readFileSync(path+'view.js','utf8');
 assert.ok(html.includes('id="estimate-rows"'));
 assert.ok(js.includes('new URLSearchParams(location.search)'));
 assert.ok(js.includes('renderEstimates()'));
 assert.ok(js.includes('patch-preview'));
 assert.ok(js.includes('dataset.floor'));
});
test('room passport exposes individual room rows and visible reasons for missing parts',()=>{
 const js=readFileSync('tools/hybrid/gf861/v2/gallery/view.js','utf8');
 assert.ok(js.includes('dataset.roomId'));
 assert.ok(js.includes('passport.skipped'));
});

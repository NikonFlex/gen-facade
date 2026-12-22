import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadModules() {
  const base = path.join(ROOT, 'tools/hybrid/gf7/gallery');
  const schema = await import(pathToFileURL(path.join(base, 'schema.mjs')).href);
  const state = await import(pathToFileURL(path.join(base, 'state.mjs')).href);
  const windiff = await import(pathToFileURL(path.join(base, 'windiff.mjs')).href);
  const builder = await import(pathToFileURL(path.join(base, 'build.mjs')).href);
  return { schema, state, windiff, builder };
}

function makeProject(width, sillB = 0.9) {
  return {
    version: '2.5',
    input: {
      plan: 'box',
      floors: 1,
      width: 12,
      depth: 8,
      roles: ['street', 'side', 'garden', 'side'],
      rooms: [
        { id: '1-1', use: 'living', wall: 2, floor: 1, from: 0, to: 8 },
        { id: '1-2', use: 'bedroom', wall: 0, floor: 1, from: 0, to: 6 },
      ],
      fixed: [
        [{ u: 3, width: 1.6, b: 0.9, t: 2.3, panes: 2, kind: 'window' }],
        [],
        [{ u: 4, width, b: sillB, t: 2.3, panes: 3, kind: 'window' }],
        [],
      ],
    },
    yard: { house: 'box-1-0-1', garden: '0', plot: 0, grade: 0, priority: 'path', day: 172, front: 90, view: 'front' },
    camera: [0.8, 0.3, 0.9],
    focus: true,
  };
}

function makeSampleData() {
  const p0 = makeProject(1.8, 0.9);
  const p1 = makeProject(2.1, 0.9);
  const p2 = makeProject(2.1, 0.35);

  const mkRun = (goal, second, steps, score) => ({ goal, second, steps, score });
  return {
    summary: 'Пилот GF7: один дом и три разных заказчика.',
    methods: [
      { id: 'agent', label: 'Qwen (агент)', mean: 14.5, improved: 4 },
      { id: 'fixed', label: 'Универсальный алгоритм', mean: 8.2, improved: 3 },
      { id: 'keyword', label: 'Правила по тексту', mean: 11.0, improved: 4 },
      { id: 'blind', label: 'Без обратной связи', mean: 6.0, improved: 2 },
      { id: 'oracle', label: 'Эталонная цель', mean: 18.0, improved: 5 },
    ],
    houses: [
      {
        id: 'h01',
        title: 'h01 · Современный дом',
        base: {
          project: p0,
          result: { living: 160, privateRays: 10, garden: 2.52 },
        },
        jobs: [
          {
            goal: 'light',
            text: 'В гостиной темно, сделайте светлее.',
            runs: {
              agent: mkRun('light', 'garden', [
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 12.5, project: p1, result: { living: 180, privateRays: 10, garden: 2.94 } },
                { id: 2, label: 'подоконник -55 см', ok: true, accepted: true, score: 25.0, project: p2, result: { living: 200, privateRays: 10, garden: 4.10 } },
                { id: 3, label: 'сдвиг +20 см', ok: false, accepted: false, score: 25.0, project: null, reason: 'простенок < 0.45 м' },
              ], 25.0),
              fixed: mkRun('balance', 'balance', [
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 12.5, project: p1, result: { living: 180, privateRays: 10, garden: 2.94 } },
                { id: 4, label: 'прочие -10 см', ok: true, accepted: false, score: 12.5, project: null, result: { living: 175, privateRays: 9, garden: 2.94 } },
                { id: 5, label: 'сдвиг -20 см', ok: false, accepted: false, score: 12.5, project: null, reason: 'выход за стену' },
              ], 12.5),
              keyword: mkRun('light', 'light', [
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 12.5, project: p1, result: { living: 180, privateRays: 10, garden: 2.94 } },
                { id: 2, label: 'гостиные +40 см', ok: false, accepted: false, score: 12.5, project: null, reason: 'нет места' },
                { id: 3, label: 'сдвиг +10 см', ok: true, accepted: false, score: 12.5, project: null, result: { living: 179, privateRays: 10, garden: 2.94 } },
              ], 12.5),
              blind: mkRun('light', 'privacy', [
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 12.5, project: p1, result: { living: 180, privateRays: 10, garden: 2.94 } },
                { id: 6, label: 'прочие -20 см', ok: true, accepted: true, score: 9.0, project: p1, result: { living: 174, privateRays: 7, garden: 2.94 } },
                { id: 7, label: 'сдвиг -20 см', ok: false, accepted: false, score: 9.0, project: null, reason: 'конфликт с углом' },
              ], 9.0),
              oracle: mkRun('light', 'garden', [
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 12.5, project: p1, result: { living: 180, privateRays: 10, garden: 2.94 } },
                { id: 2, label: 'подоконник -55 см', ok: true, accepted: true, score: 25.0, project: p2, result: { living: 200, privateRays: 10, garden: 4.10 } },
                { id: 8, label: 'оптимизация света', ok: true, accepted: true, score: 28.0, project: p2, result: { living: 205, privateRays: 10, garden: 4.10 } },
              ], 28.0),
            },
          },
          {
            goal: 'privacy',
            text: 'Спальню видно с улицы.',
            runs: {
              agent: mkRun('privacy', 'privacy', [
                { id: 4, label: 'прочие -10 см', ok: true, accepted: true, score: 20.0, project: p1, result: { living: 160, privateRays: 8, garden: 2.52 } },
                { id: 5, label: 'прочие -20 см', ok: false, accepted: false, score: 20.0, project: null, reason: 'простенок' },
                { id: 6, label: 'сдвиг +20 см', ok: true, accepted: false, score: 20.0, project: null, result: { living: 160, privateRays: 8, garden: 2.52 } },
              ], 20.0),
              fixed: mkRun('balance', 'balance', [
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 0, project: p1, result: { living: 180, privateRays: 10, garden: 2.94 } },
                { id: 4, label: 'прочие -10 см', ok: true, accepted: true, score: 20.0, project: p1, result: { living: 175, privateRays: 8, garden: 2.94 } },
                { id: 6, label: 'сдвиг +20 см', ok: false, accepted: false, score: 20.0, project: null, reason: 'угол' },
              ], 20.0),
              keyword: mkRun('privacy', 'privacy', [
                { id: 4, label: 'прочие -10 см', ok: true, accepted: true, score: 20.0, project: p1, result: { living: 160, privateRays: 8, garden: 2.52 } },
                { id: 5, label: 'прочие -20 см', ok: false, accepted: false, score: 20.0, project: null, reason: 'простенок' },
                { id: 6, label: 'сдвиг +20 см', ok: true, accepted: false, score: 20.0, project: null, result: { living: 160, privateRays: 8, garden: 2.52 } },
              ], 20.0),
              blind: mkRun('privacy', 'light', [
                { id: 4, label: 'прочие -10 см', ok: true, accepted: true, score: 20.0, project: p1, result: { living: 160, privateRays: 8, garden: 2.52 } },
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 20.0, project: p1, result: { living: 180, privateRays: 8, garden: 2.94 } },
                { id: 2, label: 'подоконник -55 см', ok: true, accepted: true, score: 20.0, project: p2, result: { living: 200, privateRays: 8, garden: 4.10 } },
              ], 20.0),
              oracle: mkRun('privacy', 'privacy', [
                { id: 4, label: 'прочие -10 см', ok: true, accepted: true, score: 20.0, project: p1, result: { living: 160, privateRays: 8, garden: 2.52 } },
                { id: 9, label: 'сдвиг спальни', ok: true, accepted: true, score: 30.0, project: p2, result: { living: 160, privateRays: 7, garden: 2.52 } },
                { id: 6, label: 'проверка', ok: true, accepted: false, score: 30.0, project: null, result: { living: 160, privateRays: 7, garden: 2.52 } },
              ], 30.0),
            },
          },
          {
            goal: 'garden',
            text: 'Хочу больше остекления в сад.',
            runs: {
              agent: mkRun('garden', 'light', [
                { id: 2, label: 'подоконник -55 см', ok: true, accepted: true, score: 42.0, project: p2, result: { living: 195, privateRays: 10, garden: 3.58 } },
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 62.7, project: p2, result: { living: 200, privateRays: 10, garden: 4.10 } },
                { id: 10, label: 'сдвиг сада', ok: false, accepted: false, score: 62.7, project: null, reason: 'нет простенка' },
              ], 62.7),
              fixed: mkRun('balance', 'balance', [
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 16.7, project: p1, result: { living: 180, privateRays: 10, garden: 2.94 } },
                { id: 4, label: 'прочие -10 см', ok: true, accepted: false, score: 16.7, project: null, result: { living: 175, privateRays: 9, garden: 2.94 } },
                { id: 2, label: 'подоконник -55 см', ok: true, accepted: true, score: 62.7, project: p2, result: { living: 200, privateRays: 10, garden: 4.10 } },
              ], 62.7),
              keyword: mkRun('garden', 'garden', [
                { id: 2, label: 'подоконник -55 см', ok: true, accepted: true, score: 42.0, project: p2, result: { living: 195, privateRays: 10, garden: 3.58 } },
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 62.7, project: p2, result: { living: 200, privateRays: 10, garden: 4.10 } },
                { id: 10, label: 'сдвиг сада', ok: false, accepted: false, score: 62.7, project: null, reason: 'нет простенка' },
              ], 62.7),
              blind: mkRun('light', 'light', [
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 16.7, project: p1, result: { living: 180, privateRays: 10, garden: 2.94 } },
                { id: 2, label: 'подоконник -55 см', ok: true, accepted: true, score: 62.7, project: p2, result: { living: 200, privateRays: 10, garden: 4.10 } },
                { id: 10, label: 'сдвиг сада', ok: false, accepted: false, score: 62.7, project: null, reason: 'нет простенка' },
              ], 62.7),
              oracle: mkRun('garden', 'garden', [
                { id: 2, label: 'подоконник -55 см', ok: true, accepted: true, score: 42.0, project: p2, result: { living: 195, privateRays: 10, garden: 3.58 } },
                { id: 1, label: 'гостиные +30 см', ok: true, accepted: true, score: 62.7, project: p2, result: { living: 200, privateRays: 10, garden: 4.10 } },
                { id: 10, label: 'сдвиг сада', ok: false, accepted: false, score: 62.7, project: null, reason: 'нет простенка' },
              ], 62.7),
            },
          },
        ],
      },
    ],
  };
}

test('schema validates GF7 contract and refuses invalid payloads', async () => {
  const { schema } = await loadModules();
  assert.throws(() => schema.validateData({ summary: 'bad' }), /invalid_schema/);
  const data = makeSampleData();
  assert.equal(schema.validateData(data).houses.length, 1);
  assert.equal(schema.classifyStepOutcome({ ok: true, accepted: true }), schema.STEP_OUTCOMES.ACCEPTED);
  assert.equal(schema.classifyStepOutcome({ ok: false, accepted: false }), schema.STEP_OUTCOMES.REFUSED);
  assert.equal(schema.classifyStepOutcome({ ok: true, accepted: false }), schema.STEP_OUTCOMES.REJECTED);
  assert.match(schema.GARDEN_METRIC_NOTE_RU, /не оценка вида/i);
  assert.match(schema.EXTRA_MODE_BANNER_RU, /Ещё 36 домов/);
  assert.doesNotMatch(schema.SCORE_EXPLANATION_RU, /\bscore\b/i);
  assert.doesNotMatch(schema.METHOD_HINTS.oracle, /верхн\w*\s+ориентир/i);
  assert.doesNotMatch(schema.METHOD_HINTS.fixed, /goal\/second/i);
  assert.match(schema.METHOD_HINTS.blind, /один раз.*без перепланирования/i);
});

test('blind-only mode detects transfer and fine panels and picks 3-positive/3-distinct house', async () => {
  const { schema, state } = await loadModules();
  const data = makeSampleData();
  const makeBlindOnly = (panel, houses) => ({
    ...data,
    ...(panel ? { panel } : {}),
    methods: data.methods.filter((m) => m.id !== 'agent'),
    houses,
  });

  assert.equal(state.detectGalleryMode(data), 'main');
  assert.equal(state.isBlindOnlyMode(data), false);

  const transfer = makeBlindOnly(null, data.houses);
  assert.equal(state.detectGalleryMode(transfer), 'transfer');
  assert.equal(state.isBlindOnlyMode(transfer), true);
  assert.equal(state.pickDefaultSelection(transfer).methodId, 'blind');

  const fine = makeBlindOnly('fine', data.houses);
  assert.equal(state.detectGalleryMode(fine), 'fine');
  assert.equal(state.isBlindOnlyMode(fine), true);
  assert.equal(
    schema.FINE_MODE_BANNER_RU,
    'Дополнительная проверка · 48 домов · сдвиги окна спальни +5, −5 и +10 см · Qwen выбирает только цель'
  );
  assert.doesNotMatch(schema.FINE_MODE_BANNER_RU, /36/);

  // Relative nav links from each mode
  assert.deepEqual(
    state.buildPanelLinks('main').map((x) => [x.label, x.href]),
    [['Основной опыт', './'], ['Ещё 36 домов', 'transfer/'], ['Мелкие сдвиги', 'fine/']]
  );
  assert.deepEqual(
    state.buildPanelLinks('transfer').map((x) => [x.label, x.href]),
    [['Основной опыт', '../'], ['Ещё 36 домов', './'], ['Мелкие сдвиги', '../fine/']]
  );
  assert.deepEqual(
    state.buildPanelLinks('fine').map((x) => [x.label, x.href]),
    [['Основной опыт', '../'], ['Ещё 36 домов', '../transfer/'], ['Мелкие сдвиги', './']]
  );

  // Build a house with 3 positive blind scores and 3 distinct final input.fixed geometries
  const pA = makeProject(1.9, 0.9);
  const pB = makeProject(2.0, 0.7);
  const pC = makeProject(2.1, 0.5);
  const mkJob = (goal, proj, score) => ({
    goal,
    text: `Запрос ${goal}`,
    runs: {
      blind: {
        goal,
        second: goal,
        score,
        steps: [{ id: 0, label: 's', ok: true, accepted: true, score, project: proj, result: { living: 170, privateRays: 8, garden: 3.1 } }],
      },
    },
  });
  const goodHouse = {
    id: 'h09',
    title: 'h09 · Три разных',
    base: { project: makeProject(1.8, 0.9), result: { living: 160, privateRays: 10, garden: 2.5 } },
    jobs: [mkJob('light', pA, 10), mkJob('privacy', pB, 15), mkJob('garden', pC, 20)],
  };
  const fineWithGood = makeBlindOnly('fine', [data.houses[0], goodHouse]);
  const def = state.pickDefaultSelection(fineWithGood);
  assert.equal(def.houseId, 'h09');
  assert.equal(def.goal, 'garden');
  assert.equal(def.methodId, 'blind');
});

test('precision mode, precision link, default side for goal, and revert/decision wording', async () => {
  const { schema, state } = await loadModules();
  assert.equal(state.detectPrecisionMode('/gf7/web/index.html'), 'int8');
  assert.equal(state.detectPrecisionMode('/gf7/web/transfer/'), 'int8');
  assert.equal(state.detectPrecisionMode('/gf7/web/reference/'), 'reference');
  assert.equal(state.detectPrecisionMode('/gf7/web/reference/fine/index.html'), 'reference');
  assert.equal(state.detectPrecisionMode('/gf7/web/my-reference/'), 'int8');
  // Explicit data.precision takes precedence even when served as site root (/index.html)
  assert.equal(state.detectPrecisionMode('/index.html', 'reference'), 'reference');
  assert.equal(state.detectPrecisionMode('/gf7/web/reference/index.html', 'int8'), 'int8');

  assert.equal(schema.PRECISION_LABELS.int8, 'Первичный опыт · Qwen INT8');
  assert.equal(schema.PRECISION_LABELS.reference, 'Дополнительный опыт · Qwen без INT8');

  assert.equal(state.buildPrecisionHref('reference/', '#h01/garden/agent/3'), 'reference/#h01/garden/agent/3');
  assert.equal(state.buildPrecisionHref('../', '#h02/light/blind/2'), '../#h02/light/blind/2');
  assert.equal(state.buildPrecisionHref('', '#h01/light/agent/1'), null);

  assert.equal(state.defaultSideForGoal('garden'), 'garden');
  assert.equal(state.defaultSideForGoal('light'), 'street');
  assert.equal(state.defaultSideForGoal('privacy'), 'street');

  assert.equal(
    state.formatDecisionDetail({ ok: true, accepted: true, score: 12.5 }),
    'Результат сохранён: +12.5% по цели клиента.'
  );
  assert.equal(
    state.formatDecisionDetail({ ok: true, accepted: false, score: 12.5 }),
    'Проба не улучшила результат. Остался прежний вариант.'
  );
  assert.equal(
    state.formatDecisionDetail({ ok: false, accepted: false, reason: 'простенок' }),
    'Причина отказа: простенок.'
  );
});

test('state restores last accepted project and metrics, handles score drop and hash', async () => {
  const { state } = await loadModules();
  const data = makeSampleData();
  const house = data.houses[0];

  // Step 3 on h01/light/agent is refused (project=null) -> restores step 2 (width=2.1, b=0.35, living=200)
  const s3 = state.resolveStepState(house, 'light', 'agent', 3);
  assert.equal(s3.reverted, true);
  assert.equal(s3.bestStepIdx, 2);
  assert.equal(s3.project.input.fixed[2][0].b, 0.35);
  assert.equal(s3.result.living, 200);
  assert.equal(s3.result.garden, 4.1);
  assert.equal(s3.score, 25.0);

  // Hash format #h01/light/agent/3
  assert.deepEqual(
    state.parseHash('#h01/light/agent/3', data),
    { houseId: 'h01', goal: 'light', methodId: 'agent', step: 3 }
  );
  assert.equal(state.formatHash('h01', 'light', 'agent', 3), '#h01/light/agent/3');

  // Gap to oracle detected for agent on h01/light (25.0 vs 28.0)
  const lossInfo = state.describeLossVsOracle(house, 'light', 'agent');
  assert.equal(lossInfo.behindOracle, true);
  assert.equal(lossInfo.gap, 3.0);

  // Lifecycle guard
  const init = state.createInitialState();
  assert.throws(() => state.transitionLoad(init, state.LOAD_STATES.READY), /invalid_transition/);
});

test('windiff detects sill height (b) changes in addition to width and shift', async () => {
  const { windiff } = await loadModules();
  const p0 = makeProject(1.8, 0.9);
  const p2 = makeProject(2.1, 0.35);

  assert.deepEqual(windiff.computeWindowDiffs(p0, structuredClone(p0)), []);

  const diffs = windiff.computeWindowDiffs(p0, p2);
  assert.equal(diffs.length, 1);
  assert.equal(diffs[0].wallIdx, 2);
  const ch = diffs[0].changes[0];
  assert.equal(ch.widthBeforeCm, 180);
  assert.equal(ch.widthAfterCm, 210);
  assert.equal(ch.sillBeforeCm, 90);
  assert.equal(ch.sillAfterCm, 35);
  assert.equal(ch.sillChanged, true);
});

test('buildGallery copies UI and Studio into --out without touching data.json', async () => {
  const { builder } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf7gallery-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const stubStudio = path.join(tmpDir, 'studio.html');
    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(stubStudio, '<!doctype html><title>Studio Stub</title>');

    const sentinel = JSON.stringify({ sentinel: 'keep-gf7-data' });
    fs.writeFileSync(path.join(outDir, 'data.json'), sentinel);

    const report = builder.buildGallery({ out: outDir, studio: stubStudio });
    assert.equal(report.outDir, outDir);
    assert.ok(fs.existsSync(path.join(outDir, 'index.html')));
    assert.ok(fs.existsSync(path.join(outDir, 'app.mjs')));
    assert.ok(fs.existsSync(path.join(outDir, 'studio/index.html')));
    assert.equal(fs.readFileSync(path.join(outDir, 'data.json'), 'utf8'), sentinel);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

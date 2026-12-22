import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadModules() {
  const schema = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf6/gallery/schema.mjs')).href);
  const state = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf6/gallery/state.mjs')).href);
  const windiff = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf6/gallery/windiff.mjs')).href);
  const builder = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf6/gallery/build.mjs')).href);
  return { schema, state, windiff, builder };
}

function makeSampleProject(width) {
  return {
    version: '2.5',
    input: {
      plan: 'box',
      floors: 1,
      width: 12,
      depth: 8,
      points: [[0, 0], [1, 0], [1, 1], [0, 1]],
      roles: ['street', 'side', 'garden', 'side'],
      rooms: [
        { id: '1-1', use: 'living', wall: 0, floor: 1, from: 0, to: 6 },
        { id: '1-2', use: 'bedroom', wall: 2, floor: 1, from: 0, to: 6 },
      ],
      fixed: [
        [{ u: 3, width, b: 0.9, t: 2.3, panes: 3, kind: 'window' }],
        [],
        [{ u: 3, width: 1.6, b: 0.9, t: 2.3, panes: 2, kind: 'window' }],
        [],
      ],
    },
    yard: { house: 'box-1-0-1', garden: '0', plot: 0, grade: 0, priority: 'path', day: 172, front: 90, view: 'front' },
    camera: [0.8, 0.3, 0.9],
    focus: true,
  };
}

function makeSampleData() {
  const p0 = makeSampleProject(1.8);
  const p1 = makeSampleProject(2.0);
  const p2 = makeSampleProject(2.1);
  return {
    summary: 'Пилот GF6: агент и альтернативные методы за 3 попытки.',
    methods: [
      { id: 'agent', label: 'Агент Qwen (локально)', mean: 11.2, improved: 2 },
      { id: 'blind', label: 'LLM без обратной связи', mean: 6.4, improved: 1 },
      { id: 'rules', label: 'Адаптивные правила', mean: 10.5, improved: 2 },
      { id: 'net', label: 'Предварительная нейросеть', mean: 8.1, improved: 1 },
      { id: 'custom_beam', label: 'Доп. метод (лучевой)', mean: 9.0, improved: 2 },
    ],
    houses: [
      {
        id: 'h01',
        title: 'h01 · Без отказов',
        base: { lux: 180, rays: 10, score: 0, project: p0 },
        runs: {
          agent: [
            { action: 1, label: 'гостиные +20 см', reason: 'Увеличиваем проём гостиной', accepted: true, ok: true, feedback: 'Принято', lux: 205, rays: 10, score: 6.9, project: p1 },
            { action: 2, label: 'прочие -10 см', reason: 'Снижаем обзор спален', accepted: true, ok: true, feedback: 'Принято', lux: 205, rays: 8, score: 16.9, project: p2 },
            { action: 3, label: 'сдвиг +20 см', reason: 'Проверяем смещение от улицы', accepted: false, ok: true, feedback: 'Счёт не вырос', lux: 205, rays: 8, score: 16.9, project: null },
          ],
          blind: [
            { action: 1, label: 'гостиные +20 см', reason: 'Стандартный шаг', accepted: true, ok: true, feedback: 'Принято', lux: 205, rays: 10, score: 6.9, project: p1 },
            { action: 4, label: 'прочие -20 см', reason: 'Уменьшаем окна спален', accepted: false, ok: false, feedback: 'простенок < 0.45м', lux: 205, rays: 10, score: 6.9, project: null },
            { action: 3, label: 'сдвиг +20 см', reason: 'Сдвигаем уличные окна', accepted: false, ok: true, feedback: 'Не улучшило', lux: 205, rays: 10, score: 6.9, project: null },
          ],
          rules: [
            { action: 2, label: 'прочие -10 см', reason: 'Правило приватности', accepted: true, ok: true, feedback: 'Принято', lux: 180, rays: 8, score: 10.0, project: p1 },
            { action: 1, label: 'гостиные +20 см', reason: 'Правило света', accepted: true, ok: true, feedback: 'Принято', lux: 205, rays: 8, score: 16.9, project: p2 },
            { action: 3, label: 'сдвиг +20 см', reason: 'Доп. проверка', accepted: false, ok: true, feedback: 'Без прироста', lux: 205, rays: 8, score: 16.9, project: null },
          ],
          net: [
            { action: 1, label: 'гостиные +20 см', reason: 'Прогноз сети', accepted: true, ok: true, feedback: 'Принято', lux: 205, rays: 10, score: 6.9, project: p1 },
            { action: 4, label: 'прочие -20 см', reason: 'Прогноз сети', accepted: false, ok: false, feedback: 'выход за комнату', lux: 205, rays: 10, score: 6.9, project: null },
            { action: 2, label: 'прочие -10 см', reason: 'Прогноз сети', accepted: true, ok: true, feedback: 'Принято', lux: 205, rays: 8, score: 16.9, project: p2 },
          ],
          custom_beam: [
            { action: 1, label: 'гостиные +20 см', reason: 'Луч 1', accepted: true, ok: true, feedback: 'Принято', lux: 205, rays: 10, score: 6.9, project: p1 },
            { action: 2, label: 'прочие -10 см', reason: 'Луч 2', accepted: true, ok: true, feedback: 'Принято', lux: 205, rays: 8, score: 16.9, project: p2 },
            { action: 3, label: 'сдвиг +20 см', reason: 'Луч 3', accepted: false, ok: true, feedback: 'Не улучшило', lux: 205, rays: 8, score: 16.9, project: null },
          ],
        },
      },
      {
        id: 'h02',
        title: 'h02 · Принятие и отказ',
        base: { lux: 160, rays: 12, score: 0, project: p0 },
        runs: {
          agent: [
            { action: 1, label: 'гостиные +20 см', reason: 'Расширяем окно гостиной', accepted: true, ok: true, feedback: 'Свет вырос', lux: 192, rays: 12, score: 10.0, project: p1 },
            { action: 5, label: 'сдвиг +20 см', reason: 'Уводим спальню от лучей', accepted: false, ok: false, feedback: 'конфликт с углом', lux: 192, rays: 12, score: 10.0, project: null },
            { action: 2, label: 'прочие -10 см', reason: 'Умеренное сужение спален', accepted: true, ok: true, feedback: 'Лучей стало меньше', lux: 192, rays: 9, score: 22.5, project: p2 },
          ],
          blind: [
            { action: 5, label: 'сдвиг +20 см', reason: 'Без обратной связи', accepted: false, ok: false, feedback: 'конфликт с углом', lux: 160, rays: 12, score: 0, project: null },
            { action: 5, label: 'сдвиг +20 см', reason: 'Повтор', accepted: false, ok: false, feedback: 'конфликт с углом', lux: 160, rays: 12, score: 0, project: null },
            { action: 1, label: 'гостиные +20 см', reason: 'Свет', accepted: true, ok: true, feedback: 'Принято', lux: 192, rays: 12, score: 10.0, project: p1 },
          ],
          rules: [
            { action: 1, label: 'гостиные +20 см', reason: 'Правило света', accepted: true, ok: true, feedback: 'Принято', lux: 192, rays: 12, score: 10.0, project: p1 },
            { action: 2, label: 'прочие -10 см', reason: 'Правило приватности', accepted: true, ok: true, feedback: 'Принято', lux: 192, rays: 9, score: 22.5, project: p2 },
            { action: 3, label: 'сдвиг -20 см', reason: 'Уточнение', accepted: false, ok: true, feedback: 'Без прироста', lux: 192, rays: 9, score: 22.5, project: null },
          ],
          net: [
            { action: 2, label: 'прочие -10 см', reason: 'Топ-1 сети', accepted: true, ok: true, feedback: 'Принято', lux: 160, rays: 9, score: 12.5, project: p1 },
            { action: 5, label: 'сдвиг +20 см', reason: 'Топ-2 сети', accepted: false, ok: false, feedback: 'конфликт с углом', lux: 160, rays: 9, score: 12.5, project: null },
            { action: 1, label: 'гостиные +20 см', reason: 'Топ-3 сети', accepted: true, ok: true, feedback: 'Принято', lux: 192, rays: 9, score: 22.5, project: p2 },
          ],
          custom_beam: [
            { action: 1, label: 'гостиные +20 см', reason: 'Луч 1', accepted: true, ok: true, feedback: 'Принято', lux: 192, rays: 12, score: 10.0, project: p1 },
            { action: 2, label: 'прочие -10 см', reason: 'Луч 2', accepted: true, ok: true, feedback: 'Принято', lux: 192, rays: 9, score: 22.5, project: p2 },
            { action: 3, label: 'сдвиг -20 см', reason: 'Луч 3', accepted: false, ok: true, feedback: 'Не улучшило', lux: 192, rays: 9, score: 22.5, project: null },
          ],
        },
      },
    ],
  };
}

test('schema validates GF6 data contract and classifies step outcomes', async () => {
  const { schema } = await loadModules();
  assert.throws(() => schema.validateData({ summary: 'only summary' }), /invalid_schema/);
  const data = makeSampleData();
  assert.equal(schema.validateData(data).methods.length, 5);
  assert.equal(schema.classifyStepOutcome({ ok: true, accepted: true }), schema.STEP_OUTCOMES.ACCEPTED);
  assert.equal(schema.classifyStepOutcome({ ok: false, accepted: false }), schema.STEP_OUTCOMES.REFUSED);
  assert.equal(schema.classifyStepOutcome({ ok: true, accepted: false }), schema.STEP_OUTCOMES.REJECTED);
});

test('state restores last accepted project on null, picks default with accept+refusal, parses hash', async () => {
  const { state } = await loadModules();
  const data = makeSampleData();

  // Default picks h02 because agent has BOTH accepted step and refusal
  const def = state.pickDefaultSelection(data);
  assert.equal(def.houseId, 'h02');
  assert.equal(def.methodId, 'agent');
  assert.equal(def.step, 3);

  // Step 2 on h02/agent is refused (project=null) -> must restore step 1 project (width 2.0)
  const h02 = data.houses[1];
  const s2 = state.resolveStepState(h02, 'agent', 2);
  assert.equal(s2.reverted, true);
  assert.equal(s2.project.input.fixed[0][0].width, 2.0);

  // Step 1 on h02/blind is refused before any accept -> restores base project (width 1.8)
  const b1 = state.resolveStepState(h02, 'blind', 1);
  assert.equal(b1.reverted, true);
  assert.equal(b1.project.input.fixed[0][0].width, 1.8);

  // Hash parsing and formatting
  assert.deepEqual(state.parseHash('#h02/rules/2', data), { houseId: 'h02', methodId: 'rules', step: 2 });
  assert.deepEqual(state.parseHash('#h01/custom_beam/3', data), { houseId: 'h01', methodId: 'custom_beam', step: 3 });
  assert.equal(state.formatHash('h02', 'agent', 3), '#h02/agent/3');

  // Lifecycle transition guard
  const s0 = state.createInitialState();
  assert.throws(() => state.transitionLoad(s0, state.LOAD_STATES.READY), /invalid_transition/);
});

test('buildGallery copies UI and Studio into --out without touching existing data.json', async () => {
  const { builder } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf6gallery-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const stubStudio = path.join(tmpDir, 'studio.html');
    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(stubStudio, '<!doctype html><title>Studio Stub</title>');

    const sentinel = JSON.stringify({ sentinel: 'keep-me-intact' });
    fs.writeFileSync(path.join(outDir, 'data.json'), sentinel);

    const report = builder.buildGallery({ out: outDir, studio: stubStudio });
    assert.equal(report.outDir, outDir);
    assert.ok(fs.existsSync(path.join(outDir, 'index.html')));
    assert.ok(fs.existsSync(path.join(outDir, 'app.mjs')));
    assert.ok(fs.existsSync(path.join(outDir, 'studio/index.html')));
    // Crucial contract: existing data.json MUST NOT be touched!
    assert.equal(fs.readFileSync(path.join(outDir, 'data.json'), 'utf8'), sentinel);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('windiff detects only changed walls, supports bar without points, and respects real b/t heights', async () => {
  const { windiff } = await loadModules();
  const baseBar = {
    version: '2.5',
    input: {
      plan: 'bar',
      floors: 2,
      width: 11.5,
      depth: 7.4,
      roles: ['street', 'side', 'garden', 'side'],
      rooms: [{ id: '1-1', use: 'living', wall: 0, floor: 1, from: 0, to: 6 }],
      fixed: [
        [{ u: 3.0, width: 1.8, b: 0.9, t: 2.3, panes: 3, kind: 'window' }],
        [],
        [{ u: 4.0, width: 1.6, b: 3.7, t: 5.1, panes: 2, kind: 'window' }],
        [],
      ],
    },
  };
  // Identical project -> no diffs
  assert.deepEqual(windiff.computeWindowDiffs(baseBar, structuredClone(baseBar)), []);

  // Mutate only wall 2 (second floor window width & shift) in a copy
  const edited = structuredClone(baseBar);
  edited.input.fixed[2][0].width = 1.4;
  edited.input.fixed[2][0].u = 4.2;

  const diffs = windiff.computeWindowDiffs(baseBar, edited);
  assert.equal(diffs.length, 1);
  assert.equal(diffs[0].wallIdx, 2);
  assert.equal(diffs[0].length, 11.5);
  assert.ok(diffs[0].maxH >= 5.1);
  assert.equal(diffs[0].changes.length, 1);
  assert.equal(diffs[0].changes[0].widthBeforeCm, 160);
  assert.equal(diffs[0].changes[0].widthAfterCm, 140);
  assert.equal(diffs[0].changes[0].shiftCm, 20);
});

test('describeBlindComparison compares agent step 2/3 against parallel blind branch', async () => {
  const { state } = await loadModules();
  const data = makeSampleData();
  const h01 = data.houses[0];
  const h02 = data.houses[1];

  // Step 1 or non-agent -> null
  assert.equal(state.describeBlindComparison(h01, 'agent', 1), null);
  assert.equal(state.describeBlindComparison(h01, 'rules', 2), null);

  // h01 step 2: agent=2, blind=4, prior step 1 was same (both action 1)
  const c12 = state.describeBlindComparison(h01, 'agent', 2);
  assert.equal(c12.sameChoice, false);
  assert.equal(c12.sameHistory, true);
  assert.match(c12.text, /#4/);

  // h01 step 3: agent=3, blind=3, prior step 2 differed -> same choice in separate branch
  const c13 = state.describeBlindComparison(h01, 'agent', 3);
  assert.equal(c13.sameChoice, true);
  assert.equal(c13.sameHistory, false);
  assert.match(c13.text, /Тот же выбор/i);
  assert.match(c13.text, /отдельн/i);

  // h02 step 2: agent=5, blind=5, prior step 1 differed (agent=1 vs blind=5) -> separate branch
  const c22 = state.describeBlindComparison(h02, 'agent', 2);
  assert.equal(c22.sameChoice, true);
  assert.equal(c22.sameHistory, false);
});


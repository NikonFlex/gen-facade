import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadModules() {
  const base = path.join(ROOT, 'tools/hybrid/gf83/gallery');
  const schema = await import(pathToFileURL(path.join(base, 'schema.mjs')).href);
  const state = await import(pathToFileURL(path.join(base, 'state.mjs')).href);
  const build = await import(pathToFileURL(path.join(base, 'build.mjs')).href);
  return { schema, state, build };
}

function makeSampleData() {
  const proj = { version: '2.5', input: { roof: 'flat', theme: 3 }, yard: { garden: '0' }, camera: [0, 0, 1], focus: true };
  return {
    summary: {
      strict: { n: 2, full: 0, s: 25.0, a: 70.0 },
      flow: { n: 2, full: 1, s: 75.0, a: 78.0 },
      trim: { n: 2, full: 1, s: 75.0, a: 78.0 },
      color: { n: 2, full: 1, s: 75.0, a: 83.0 },
    },
    houses: [
      {
        id: '471-h01',
        project: proj,
        trials: [
          {
            label: 'Исходник',
            ok: true,
            reason: '',
            strictReason: '',
            issues: [],
            exception: 'none',
            evidence: { flow: null, lost: [], note: '' },
            fields: [],
            patch: null,
            s: 0,
            a: 66.7,
            signals: { living: 140, garden: 'Скандинавский' },
            facts: { roof: 'flat', delta: null, hasBelt: false, belt: true },
            rules: [{ label: 'Выпуски', pass: true }],
          },
        ],
        picks: { strict: 0, flow: 0, trim: 0, color: 0 },
      },
      {
        id: '471-h07',
        project: proj,
        trials: [
          {
            label: 'Исходник',
            ok: true,
            reason: '',
            strictReason: '',
            issues: [],
            exception: 'none',
            evidence: { flow: null, lost: [], note: '' },
            fields: [],
            patch: null,
            s: 0,
            a: 66.7,
            signals: { living: 150, garden: 'Скандинавский' },
            facts: { roof: 'flat', delta: null, hasBelt: true, belt: true },
            rules: [{ label: 'Выпуски', pass: true }],
          },
          {
            label: 'Отказ strict',
            ok: false,
            reason: 'уменьшились выпуски',
            strictReason: 'outlets',
            issues: ['Снизилось число выпусков водостока'],
            exception: 'none',
            evidence: { flow: null, lost: [], note: '' },
            fields: ['input.roof'],
            patch: null,
            s: null,
            a: null,
            signals: null,
            facts: null,
            rules: [],
          },
          {
            label: 'Односкатная + дерево (водосток)',
            ok: true,
            reason: '',
            strictReason: 'outlets',
            issues: ['Экспериментальное исключение по водостоку'],
            exception: 'flow',
            evidence: {
              flow: { ok: true, reason: '', paths: [{ plane: 0, walls: [1] }], missingWalls: [], lowWalls: [1], outlets: 1 },
              lost: [],
              note: 'Путь воды подтверждён',
            },
            fields: ['input.roof', 'input.secondary', 'input.finish'],
            patch: { input: { set: { roof: 'shed', secondary: 'wood', finish: 'entry' }, del: [] } },
            s: 100,
            a: 83.3,
            signals: { living: 150, garden: 'Скандинавский' },
            facts: { roof: 'shed', delta: 0.081, hasBelt: true, belt: true },
            rules: [{ label: 'Выпуски', pass: true }],
          },
          {
            label: 'Тот же проект + оттенок дерева',
            ok: true,
            reason: '',
            strictReason: 'outlets',
            issues: [],
            exception: 'flow',
            evidence: { flow: null, lost: [], note: 'Заменён только цвет акцента' },
            fields: ['input.roof', 'input.secondary', 'input.finish', 'input.colors'],
            patch: { input: { set: { roof: 'shed', secondary: 'wood', finish: 'entry', colors: [1, 2] }, del: [] } },
            s: 100,
            a: 100,
            signals: { living: 150, garden: 'Скандинавский' },
            facts: { roof: 'shed', delta: 0.215, hasBelt: true, belt: true },
            rules: [{ label: 'Контраст OKLab', pass: true }],
          },
        ],
        picks: { strict: 0, flow: 2, trim: 2, color: 3 },
        agents: {
          solo: [{ role: 'Универсал', label: 'Шаг 1', trial: 1 }, { role: 'Универсал', label: 'Шаг 2', trial: 2 }],
          team: [{ role: 'Архитектор', label: 'Крыша', trial: 2 }, { role: 'Дизайнер', label: 'Цвет', trial: 3 }],
          rules: [{ role: 'Правила', label: 'Водосток', trial: 2 }],
        },
      },
    ],
  };
}

test('schema defines 4 methods, exception explanations, and escapes HTML', async () => {
  const { schema } = await loadModules();
  assert.throws(() => schema.validateData({}), /invalid_schema/);
  assert.equal(schema.validateData(makeSampleData()).houses.length, 2);
  assert.equal(schema.METHODS.map((m) => m.id).join(','), 'strict,flow,trim,color');
  assert.match(schema.EXCEPTION_LABELS.flow, /водосток/i);
  assert.match(schema.EXCEPTION_LABELS.trim, /110|112|фронтон/i);
  assert.match(schema.REQUEST_NOTE_RU, /поменять тип крыши и выделить вход деревом/i);
  assert.match(schema.REQUEST_NOTE_RU, /S даёт по 50 баллов/i);
  assert.match(schema.AGENTS_NOTE_RU, /Одна локальная Qwen/i);
  assert.match(schema.formatExceptionLabel('none', false), /не допущен/i);
  assert.doesNotMatch(schema.formatExceptionLabel('none', false), /стандартный допуск/i);
  assert.equal(schema.formatStrictReasonRu('outlets'), 'уменьшилось число выпусков водостока');
  assert.equal(schema.formatStrictReasonRu('unknown-code'), '');
  assert.equal(
    schema.formatFlowPathsRu([{ plane: 0, walls: [1, 3] }, { plane: 2, walls: [4] }]),
    'плоскость 0 → стены 1, 3; плоскость 2 → стены 4'
  );
  assert.match(schema.METHODS[1].label, /\+\s*Водосток/);
  assert.match(schema.METHODS[2].label, /\+\s*Детали/);
  assert.match(schema.METHODS[3].label, /\+\s*Контраст/);
  assert.match(schema.escapeHtml('<a>&"x"</a>'), /&lt;a&gt;&amp;&quot;x&quot;&lt;\/a&gt;/);
});

test('selectHouseState falls back to flow when switching from team/solo to house without agents', async () => {
  const { state } = await loadModules();
  const data = makeSampleData();
  const s0 = { ...state.createInitialState(), houseId: '471-h07', mode: 'team', trialIdx: 2 };
  const switchedNoAgents = state.selectHouseState(s0, data.houses[0]);
  assert.equal(switchedNoAgents.houseId, '471-h01');
  assert.equal(switchedNoAgents.mode, 'flow');
  assert.equal(switchedNoAgents.trialIdx, null);

  const switchedWithAgents = state.selectHouseState(s0, data.houses[1]);
  assert.equal(switchedWithAgents.mode, 'team');
  assert.equal(switchedWithAgents.trialIdx, null);
});

test('state chooses flow-win house by default, parses #id/flow and #id/team, and picks best agent trial', async () => {
  const { state } = await loadModules();
  const data = makeSampleData();

  // Default picks 471-h07 because flow beats strict there
  assert.deepEqual(state.pickDefaultSelection(data), { houseId: '471-h07', mode: 'flow' });
  assert.deepEqual(state.parseHash('#471-h07/flow', data), { houseId: '471-h07', mode: 'flow' });
  assert.deepEqual(state.parseHash('#471-h07/team', data), { houseId: '471-h07', mode: 'team' });
  assert.deepEqual(state.parseHash('#471-h07/solo', data), { houseId: '471-h07', mode: 'solo' });
  assert.deepEqual(state.parseHash('#471-h07/rules', data), { houseId: '471-h07', mode: 'rules' });

  const h07 = data.houses[1];
  assert.equal(state.pickBestAgentTrial(h07, 'solo'), 2); // trial 2 (S=100, A=83.3) beats 0 and refused 1
  assert.equal(state.pickBestAgentTrial(h07, 'team'), 3); // trial 3 (S=100, A=100) beats 2 and 0
  assert.equal(state.pickBestAgentTrial(data.houses[0], 'team'), 0); // no agents -> base 0

  // Filters
  const flowWins = state.filterHouses(data, { filter: 'flow_win', query: '' });
  assert.deepEqual(flowWins.map((h) => h.id), ['471-h07']);
  const withAgents = state.filterHouses(data, { filter: 'has_agents', query: '' });
  assert.deepEqual(withAgents.map((h) => h.id), ['471-h07']);
});

test('buildGallery copies GF8.3 UI, gf8 viewport/patch and studio without touching data.json', async () => {
  const { build } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf83gal-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const studio = path.join(tmpDir, 'studio.html');
    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(studio, '<!doctype html><title>Stub</title>');
    const sentinel = JSON.stringify({ sentinel: 'keep-gf83-data' });
    fs.writeFileSync(path.join(outDir, 'data.json'), sentinel);

    build.buildGallery({ out: outDir, studio });
    assert.ok(fs.existsSync(path.join(outDir, 'index.html')));
    assert.ok(fs.existsSync(path.join(outDir, 'patch.mjs')));
    assert.ok(fs.existsSync(path.join(outDir, 'viewport.mjs')));
    assert.ok(fs.existsSync(path.join(outDir, 'studio/index.html')));
    assert.equal(fs.readFileSync(path.join(outDir, 'data.json'), 'utf8'), sentinel);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

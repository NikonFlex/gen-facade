import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();
const REAL_HOUSES_DIR = '/root/dev/gf40/outputs/final431/source/houses';
const REAL_STUDIO = '/root/dev/gf40/outputs/final431/source/studio/index.html';

async function loadModules() {
  const schema = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf5/gallery/schema.mjs')).href);
  const state = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf5/gallery/state.mjs')).href);
  const builder = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf5/gallery/build.mjs')).href);
  return { schema, state, builder };
}

function writeSyntheticHouse(dir, id) {
  fs.mkdirSync(dir, { recursive: true });
  const project = {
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
        [{ u: 3, width: 1.8, b: 0.9, t: 2.3, panes: 3, kind: 'window' }],
        [],
        [{ u: 3, width: 1.6, b: 0.9, t: 2.3, panes: 2, kind: 'window' }],
        [],
      ],
    },
    yard: { house: 'box-1-0-1', garden: '0', plot: 0, grade: 0, priority: 'path', day: 172, front: 90, view: 'front' },
    camera: [0.8, 0.3, 0.9],
    focus: true,
  };
  fs.writeFileSync(path.join(dir, 'project.json'), JSON.stringify(project));
  fs.writeFileSync(path.join(dir, 'card.json'), JSON.stringify({ id, label: 'Тестовый дом', floors: 1, area: 96, roof: 'Плоская' }));
}

function makeMockFixture(tmpDir) {
  const rowsDir = path.join(tmpDir, 'rows');
  fs.mkdirSync(rowsDir, { recursive: true });

  const hasReal = fs.existsSync(REAL_HOUSES_DIR) && fs.existsSync(REAL_STUDIO);
  const houses = ['h01', 'h02', 'h03'];
  const index = houses.map((h) => {
    const dir = hasReal ? path.join(REAL_HOUSES_DIR, h) : path.join(tmpDir, 'houses', h);
    if (!hasReal) writeSyntheticHouse(dir, h);
    return { id: `final431-${h}`, dir, split: 'test' };
  });
  fs.writeFileSync(path.join(tmpDir, 'index.json'), JSON.stringify(index, null, 2));

  let studioPath = REAL_STUDIO;
  if (!hasReal) {
    studioPath = path.join(tmpDir, 'studio-stub.html');
    fs.writeFileSync(studioPath, '<!doctype html><title>Studio Stub</title>');
  }

  const actions = [
    { id: 1, living: 20, standard: 0, shift: 0 },
    { id: 2, living: 0, standard: -20, shift: 0 },
    { id: 3, living: 20, standard: -10, shift: 20 },
  ];
  fs.writeFileSync(path.join(tmpDir, 'actions.json'), JSON.stringify(actions, null, 2));

  const editCode = `
export function apply(project, action) {
  const next = structuredClone(project);
  if (!action || action.id === 0) return next;
  const dw = (action.living || action.standard || 0) / 100;
  for (const wall of next.input.fixed || []) {
    for (const item of wall) {
      if (item.kind === 'window') {
        item.width = Math.max(0.6, Number((item.width + dw * 0.25).toFixed(2)));
      }
    }
  }
  return next;
}
`;
  fs.writeFileSync(path.join(tmpDir, 'edit.mjs'), editCode);

  const rowTemplates = {
    'final431-h01': {
      id: 'final431-h01',
      base: { living: 187.4, privateRays: 11, light: 156.9, observers: 24, outlets: 0, checks: [1, 0, 0], applied: [127], lux: { '1-6': 187.4 }, rays: { '1-4': 6 } },
      trials: [
        { action: 1, ok: true, result: { living: 215.5, privateRays: 11, light: 165.0, observers: 24, outlets: 0, checks: [1, 0, 0], applied: [127], lux: { '1-6': 215.5 }, rays: { '1-4': 6 } }, ms: 1.1 },
        { action: 2, ok: true, result: { living: 185.0, privateRays: 8, light: 155.0, observers: 21, outlets: 0, checks: [1, 0, 0], applied: [127], lux: { '1-6': 185.0 }, rays: { '1-4': 4 } }, ms: 1.2 },
        { action: 3, ok: false, reason: 'joint.guard: простенок < 0.45м', ms: 0.3 },
      ],
    },
    'final431-h02': {
      id: 'final431-h02',
      base: { living: 160.0, privateRays: 10, light: 140.0, observers: 20, outlets: 0, checks: [1, 0, 0], applied: [127], lux: { '1-6': 160.0 }, rays: { '1-4': 5 } },
      trials: [
        { action: 1, ok: true, result: { living: 176.0, privateRays: 10, light: 148.0, observers: 20, outlets: 0, checks: [1, 0, 0], applied: [127], lux: { '1-6': 176.0 }, rays: { '1-4': 5 } }, ms: 1.0 },
        { action: 2, ok: true, result: { living: 160.0, privateRays: 7, light: 140.0, observers: 17, outlets: 0, checks: [1, 0, 0], applied: [127], lux: { '1-6': 160.0 }, rays: { '1-4': 3 } }, ms: 1.0 },
        { action: 3, ok: true, result: { living: 174.0, privateRays: 8, light: 145.0, observers: 18, outlets: 0, checks: [1, 0, 0], applied: [127], lux: { '1-6': 174.0 }, rays: { '1-4': 4 } }, ms: 1.1 },
      ],
    },
    'final431-h03': {
      id: 'final431-h03',
      base: { living: 210.0, privateRays: 8, light: 180.0, observers: 16, outlets: 0, checks: [1, 0, 0], applied: [127], lux: { '1-6': 210.0 }, rays: { '1-4': 4 } },
      trials: [
        { action: 1, ok: false, reason: 'grid: выход за границу комнаты', ms: 0.2 },
        { action: 2, ok: false, reason: 'plan: конфликт с углом', ms: 0.2 },
        { action: 3, ok: false, reason: 'joint.guard: потерян код отделки', ms: 0.2 },
      ],
    },
  };
  for (const [id, row] of Object.entries(rowTemplates)) {
    fs.writeFileSync(path.join(rowsDir, `${id}.json`), JSON.stringify(row, null, 2));
  }

  const gallery = {
    title: 'Пилот gf#782 · Сравнение методов поиска фасада',
    summary: 'Нейросеть MLP-2 опережает сильнейший программный метод (жадный) на +1.9 п.п. при K=3.',
    network: 'mlp2',
    methods: [
      { method: 'base', label: 'Исходник', score: 0.0, improved: 0 },
      { method: 'heuristic', label: 'Эвристика', score: 6.2, improved: 5 },
      { method: 'prior', label: 'Частотный порядок', score: 7.5, improved: 6 },
      { method: 'greedy', label: 'Жадный поиск', score: 8.0, improved: 6 },
      { method: 'analytic', label: 'Аналитический', score: 7.1, improved: 5 },
      { method: 'mlp1', label: 'Сеть MLP-1', score: 8.1, improved: 6 },
      { method: 'mlp2', label: 'Сеть MLP-2', score: 9.9, improved: 7 },
      { method: 'oracle', label: 'Полный перебор', score: 11.4, improved: 7 },
    ],
    cases: [
      { id: 'final431-h01', goal: 'light', method: 'base', action: 0, score: 0, attempts: [] },
      { id: 'final431-h01', goal: 'light', method: 'heuristic', action: 2, score: 0, attempts: [2, 3, 1] },
      { id: 'final431-h01', goal: 'light', method: 'prior', action: 0, score: 0, attempts: [3, 2] },
      { id: 'final431-h01', goal: 'light', method: 'greedy', action: 0, score: 0, attempts: [3, 2] },
      { id: 'final431-h01', goal: 'light', method: 'analytic', action: 1, score: 15.0, attempts: [1, 2, 3] },
      { id: 'final431-h01', goal: 'light', method: 'mlp1', action: 1, score: 15.0, attempts: [1, 3, 2] },
      { id: 'final431-h01', goal: 'light', method: 'mlp2', action: 1, score: 15.0, attempts: [3, 1, 2] },
      { id: 'final431-h01', goal: 'light', method: 'oracle', action: 1, score: 15.0, attempts: [1, 2, 3] },

      { id: 'final431-h01', goal: 'privacy', method: 'base', action: 0, score: 0, attempts: [] },
      { id: 'final431-h01', goal: 'privacy', method: 'heuristic', action: 2, score: 27.3, attempts: [2, 1, 3] },
      { id: 'final431-h01', goal: 'privacy', method: 'prior', action: 2, score: 27.3, attempts: [2, 1, 3] },
      { id: 'final431-h01', goal: 'privacy', method: 'greedy', action: 2, score: 27.3, attempts: [2, 1, 3] },
      { id: 'final431-h01', goal: 'privacy', method: 'analytic', action: 2, score: 27.3, attempts: [2, 1, 3] },
      { id: 'final431-h01', goal: 'privacy', method: 'mlp1', action: 2, score: 27.3, attempts: [2, 1, 3] },
      { id: 'final431-h01', goal: 'privacy', method: 'mlp2', action: 2, score: 27.3, attempts: [2, 1, 3] },
      { id: 'final431-h01', goal: 'privacy', method: 'oracle', action: 2, score: 27.3, attempts: [1, 2, 3] },

      { id: 'final431-h01', goal: 'balance', method: 'base', action: 0, score: 0, attempts: [] },
      { id: 'final431-h01', goal: 'balance', method: 'heuristic', action: 1, score: 7.5, attempts: [1, 3, 2] },
      { id: 'final431-h01', goal: 'balance', method: 'prior', action: 1, score: 7.5, attempts: [1, 3, 2] },
      { id: 'final431-h01', goal: 'balance', method: 'greedy', action: 1, score: 7.5, attempts: [1, 3, 2] },
      { id: 'final431-h01', goal: 'balance', method: 'analytic', action: 1, score: 7.5, attempts: [1, 3, 2] },
      { id: 'final431-h01', goal: 'balance', method: 'mlp1', action: 2, score: 13.0, attempts: [3, 2, 1] },
      { id: 'final431-h01', goal: 'balance', method: 'mlp2', action: 2, score: 13.0, attempts: [3, 2, 1] },
      { id: 'final431-h01', goal: 'balance', method: 'oracle', action: 2, score: 13.0, attempts: [1, 2, 3] },

      { id: 'final431-h02', goal: 'light', method: 'base', action: 0, score: 0, attempts: [] },
      { id: 'final431-h02', goal: 'light', method: 'heuristic', action: 1, score: 10.0, attempts: [1, 2, 3] },
      { id: 'final431-h02', goal: 'light', method: 'prior', action: 1, score: 10.0, attempts: [1, 2, 3] },
      { id: 'final431-h02', goal: 'light', method: 'greedy', action: 1, score: 10.0, attempts: [1, 2, 3] },
      { id: 'final431-h02', goal: 'light', method: 'analytic', action: 1, score: 10.0, attempts: [1, 2, 3] },
      { id: 'final431-h02', goal: 'light', method: 'mlp1', action: 3, score: 8.75, attempts: [3, 2] },
      { id: 'final431-h02', goal: 'light', method: 'mlp2', action: 3, score: 8.75, attempts: [3, 2] },
      { id: 'final431-h02', goal: 'light', method: 'oracle', action: 1, score: 10.0, attempts: [1, 2, 3] },

      { id: 'final431-h02', goal: 'privacy', method: 'base', action: 0, score: 0, attempts: [] },
      { id: 'final431-h02', goal: 'privacy', method: 'heuristic', action: 3, score: 20.0, attempts: [3, 1] },
      { id: 'final431-h02', goal: 'privacy', method: 'prior', action: 3, score: 20.0, attempts: [3, 1] },
      { id: 'final431-h02', goal: 'privacy', method: 'greedy', action: 3, score: 20.0, attempts: [3, 1] },
      { id: 'final431-h02', goal: 'privacy', method: 'analytic', action: 3, score: 20.0, attempts: [3, 1] },
      { id: 'final431-h02', goal: 'privacy', method: 'mlp1', action: 2, score: 30.0, attempts: [2, 3, 1] },
      { id: 'final431-h02', goal: 'privacy', method: 'mlp2', action: 2, score: 30.0, attempts: [2, 3, 1] },
      { id: 'final431-h02', goal: 'privacy', method: 'oracle', action: 2, score: 30.0, attempts: [1, 2, 3] },

      { id: 'final431-h02', goal: 'balance', method: 'base', action: 0, score: 0, attempts: [] },
      { id: 'final431-h02', goal: 'balance', method: 'heuristic', action: 1, score: 5.0, attempts: [1, 2] },
      { id: 'final431-h02', goal: 'balance', method: 'prior', action: 1, score: 5.0, attempts: [1, 2] },
      { id: 'final431-h02', goal: 'balance', method: 'greedy', action: 1, score: 5.0, attempts: [1, 2] },
      { id: 'final431-h02', goal: 'balance', method: 'analytic', action: 1, score: 5.0, attempts: [1, 2] },
      { id: 'final431-h02', goal: 'balance', method: 'mlp1', action: 3, score: 14.4, attempts: [3, 1] },
      { id: 'final431-h02', goal: 'balance', method: 'mlp2', action: 3, score: 14.4, attempts: [3, 1] },
      { id: 'final431-h02', goal: 'balance', method: 'oracle', action: 2, score: 15.0, attempts: [1, 2, 3] },

      ...['light', 'privacy', 'balance'].flatMap((goal) =>
        ['base', 'heuristic', 'prior', 'greedy', 'analytic', 'mlp1', 'mlp2', 'oracle'].map((method) => ({
          id: 'final431-h03',
          goal,
          method,
          action: 0,
          score: 0,
          attempts: method === 'base' ? [] : [1, 2, 3],
        }))
      ),
    ],
  };
  fs.writeFileSync(path.join(tmpDir, 'gallery.json'), JSON.stringify(gallery, null, 2));

  return {
    gallery: path.join(tmpDir, 'gallery.json'),
    index: path.join(tmpDir, 'index.json'),
    rows: rowsDir,
    actions: path.join(tmpDir, 'actions.json'),
    edit: path.join(tmpDir, 'edit.mjs'),
    studio: studioPath,
    out: path.join(tmpDir, 'site'),
  };
}

function dirSizeBytes(dir) {
  let total = 0;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    total += entry.isDirectory() ? dirSizeBytes(full) : fs.statSync(full).size;
  }
  return total;
}

test('schema validates contract, attempts, and picks strongest programmatic method', async () => {
  const { schema } = await loadModules();
  assert.throws(() => schema.validateGallery({ title: 'x' }), /invalid_schema/);
  const strongest = schema.pickStrongestProgrammatic(
    [
      { method: 'base', label: 'Исходник', score: 0, improved: 0 },
      { method: 'heuristic', label: 'Эвристика', score: 6.2, improved: 5 },
      { method: 'prior', label: 'Частотный', score: 7.5, improved: 6 },
      { method: 'greedy', label: 'Жадный', score: 8.0, improved: 6 },
      { method: 'analytic', label: 'Аналитический', score: 7.1, improved: 5 },
      { method: 'mlp2', label: 'MLP-2', score: 9.9, improved: 7 },
      { method: 'oracle', label: 'Перебор', score: 11.4, improved: 7 },
    ],
    new Set(['base', 'heuristic', 'prior', 'greedy', 'analytic', 'mlp2', 'oracle']),
    'mlp2'
  );
  assert.equal(strongest, 'greedy');
});

test('state machine transitions, hash parsing, framing and default diff selection', async () => {
  const { state } = await loadModules();
  const s0 = state.createInitialState();
  assert.equal(s0.loadState, state.LOAD_STATES.IDLE);
  const s1 = state.transitionLoad(s0, state.LOAD_STATES.LOADING);
  const s2 = state.transitionLoad(s1, state.LOAD_STATES.READY);
  assert.equal(s2.loadState, state.LOAD_STATES.READY);
  assert.throws(() => state.transitionLoad(s0, state.LOAD_STATES.READY), /invalid_transition/);

  const preview = state.buildPreviewProject({ camera: [0.8, 0.3, 0.9], focus: false }, 'house', 1.25);
  assert.equal(preview.focus, true);
  assert.ok(preview.camera[2] > 1.8);

  const mockManifest = { houses: [{ id: 'final431-h01' }, { id: 'final431-h02' }] };
  assert.deepEqual(state.parseHash('#final431-h02/light', mockManifest), { houseId: 'final431-h02', goal: 'light' });
  assert.deepEqual(state.parseHash('#final431-h01', mockManifest), { houseId: 'final431-h01', goal: null });
  assert.equal(state.formatHash('final431-h02', 'privacy'), '#final431-h02/privacy');
});

test('buildGallery validates attempts membership and admissibility, builds compact site', async () => {
  const { builder, state } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf5gallery-'));
  try {
    const opts = makeMockFixture(tmpDir);
    const report = await builder.buildGallery(opts);

    assert.equal(report.houseCount, 3);
    assert.equal(report.strongestProgrammatic, 'greedy');
    assert.ok(fs.existsSync(path.join(opts.out, 'index.html')));
    assert.ok(fs.existsSync(path.join(opts.out, 'studio/index.html')));
    assert.ok(dirSizeBytes(opts.out) < 10 * 1024 * 1024);

    const manifest = JSON.parse(fs.readFileSync(path.join(opts.out, 'data/manifest.json'), 'utf8'));
    const def = state.pickDefaultSelection(manifest);
    assert.equal(def.houseId, 'final431-h01');
    assert.equal(def.goal, 'balance');

    const h01 = JSON.parse(fs.readFileSync(path.join(opts.out, 'data/houses/final431-h01.json'), 'utf8'));
    assert.deepEqual(h01.goals.light.mlp2.attempts, [3, 1, 2]);
    assert.equal(h01.goals.light.mlp2.attemptDetails[0].ok, false);
    assert.equal(h01.goals.light.mlp2.attemptDetails[1].chosen, true);

    // Reject chosen action missing from attempts
    const badGallery = JSON.parse(fs.readFileSync(opts.gallery, 'utf8'));
    badGallery.cases[6].attempts = [3, 2]; // chosen=1 not in attempts!
    const badPath = path.join(tmpDir, 'bad-gallery.json');
    fs.writeFileSync(badPath, JSON.stringify(badGallery));
    await assert.rejects(() => builder.buildGallery({ ...opts, gallery: badPath }), /missing in attempts/);

    // Reject chosen action that is refused (not admissible)
    const badRef = JSON.parse(fs.readFileSync(opts.gallery, 'utf8'));
    badRef.cases[6].action = 3;
    badRef.cases[6].attempts = [3, 1, 2];
    const badRefPath = path.join(tmpDir, 'bad-ref.json');
    fs.writeFileSync(badRefPath, JSON.stringify(badRef));
    await assert.rejects(() => builder.buildGallery({ ...opts, gallery: badRefPath }), /not admissible/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

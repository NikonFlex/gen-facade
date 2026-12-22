import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadModules() {
  const base = path.join(ROOT, 'tools/hybrid/gf82/gallery');
  const schema = await import(pathToFileURL(path.join(base, 'schema.mjs')).href);
  const state = await import(pathToFileURL(path.join(base, 'state.mjs')).href);
  const build = await import(pathToFileURL(path.join(base, 'build.mjs')).href);
  return { schema, state, build };
}

function makeSampleData() {
  const proj = { version: '2.5', input: { roof: 'flat', theme: 3 }, yard: { garden: '0' }, camera: [0, 0, 1], focus: true };
  return {
    summary: {
      known: { s: 75.0, a: 80.5, full: 2, n: 3 },
      fresh: { s: 60.0, a: 72.0, full: 1, n: 3 },
    },
    houses: [
      {
        id: '471-h01',
        project: proj,
        jobs: [
          {
            id: 'roof',
            text: 'Хочу другую скатную крышу и дерево вокруг входа.',
            trials: [
              {
                label: 'Исходник',
                ok: true,
                reason: '',
                issues: [],
                fields: [],
                s: 0,
                a: 66.7,
                parts: [{ label: 'Крыша', points: 0, max: 50 }, { label: 'Дерево', points: 0, max: 50 }],
                rules: [{ label: 'Выпуски на нижних кромках', pass: true }],
                patch: null,
                facts: { covered: true, belt: true, contrast: null, roof: 'flat', delta: 0, missingWalls: 0, red: false, wood: false, roofChanged: false, japanese: false },
                signals: { living: 160, privateRays: 8 },
              },
              {
                label: 'Прямая проба',
                ok: false,
                reason: 'compat_decor',
                issues: [{ id: 'c1', label: 'Конфликт деталей', why: 'Несовместимо с крышей', next: 'Сменить детали', type: 'conflict' }],
                fields: ['input.roof', 'input.secondary'],
                s: null,
                a: null,
                parts: [],
                rules: [],
                patch: null,
                facts: null,
                signals: null,
              },
              {
                label: 'Составная вальма + дерево',
                ok: true,
                reason: '',
                issues: [],
                fields: ['input.roof', 'input.secondary', 'input.finish'],
                s: 100,
                a: 83.3,
                parts: [{ label: 'Крыша', points: 50, max: 50 }, { label: 'Дерево', points: 50, max: 50 }],
                rules: [{ label: 'Выпуски на нижних кромках', pass: true }],
                patch: { input: { set: { roof: 'hip', secondary: 'wood', finish: 'entry' }, del: [] } },
                facts: { covered: true, belt: true, contrast: 0.14, roof: 'hip', delta: 0, missingWalls: 0, red: false, wood: true, roofChanged: true, japanese: false },
                signals: { living: 160, privateRays: 8 },
              },
            ],
            picks: { direct: 1, customer: 2, weighted: 2, pareto: 2 },
            front: [0, 2],
          },
        ],
      },
    ],
  };
}

test('schema validates GF8.2 data contract and translates fields', async () => {
  const { schema } = await loadModules();
  assert.throws(() => schema.validateData({}), /invalid_schema/);
  const data = makeSampleData();
  assert.equal(schema.validateData(data).houses.length, 1);
  assert.equal(schema.formatFieldRu('input.theme'), 'палитра');
  assert.equal(schema.formatFieldRu('input.roof'), 'тип крыши');
  assert.equal(schema.formatFieldRu('input.bands'), 'пояса фасада');
  assert.equal(schema.formatFieldRu('input.colors'), 'цвета отделки');
  assert.equal(schema.formatRoofRu('hip'), 'вальмовая');
  assert.equal(schema.escapeHtml('<script>x&"y"</script>'), '&lt;script&gt;x&amp;&quot;y&quot;&lt;/script&gt;');
  assert.match(schema.NOT_CHECKED_NOTE_RU, /конструкции/i);
  assert.match(schema.NOT_CHECKED_NOTE_RU, /гидравлики/i);
  assert.match(schema.NOT_CHECKED_NOTE_RU, /6 правил/);
});

test('state handles #471-h01/roof/customer hash, garden camera defaults, issue labels, and refusal fallback', async () => {
  const { state } = await loadModules();
  const data = makeSampleData();
  assert.deepEqual(state.defaultCameraForJob('garden'), { framing: 'plot', side: 'garden' });
  assert.deepEqual(state.defaultCameraForJob('roof'), { framing: 'house', side: 'street' });
  assert.equal(state.formatIssuesLabels(data.houses[0].jobs[0].trials[1]), 'Конфликт деталей');
  assert.deepEqual(state.parseHash('#471-h01/roof/customer', data), {
    houseId: '471-h01',
    jobId: 'roof',
    methodId: 'customer',
  });
  assert.equal(state.formatHash('471-h01', 'roof', 'customer'), '#471-h01/roof/customer');
  assert.deepEqual(state.pickDefaultSelection(data), {
    houseId: '471-h01',
    jobId: 'roof',
    methodId: 'customer',
  });

  // Refused direct trial (index 1) has ok=false, patch=null -> scene falls back to base (index 0)
  const job = data.houses[0].jobs[0];
  const ref = state.resolveTrialForView(job, 1);
  assert.equal(ref.isRefusal, true);
  assert.equal(ref.patch, null);
  assert.equal(ref.displayTrialIdx, 0);

  // Valid customer trial (index 2) keeps its own patch
  const win = state.resolveTrialForView(job, 2);
  assert.equal(win.isRefusal, false);
  assert.equal(win.displayTrialIdx, 2);
  assert.ok(win.patch);

  // OKLab MUST read facts.delta (NOT boolean facts.contrast!)
  assert.equal(state.formatOklab({ contrast: true, delta: 0.2784 }), '0.278');
  assert.equal(state.formatOklab({ contrast: true, delta: null }), 'без вставки');
  assert.equal(state.formatOklab(null), '—');

  // Natural belt labels
  assert.equal(state.formatBeltFact({ hasBelt: false, belt: true }), 'без исходного пояса');
  assert.equal(state.formatBeltFact({ hasBelt: true, belt: true }), 'пояс сохранён');
  assert.equal(state.formatBeltFact({ hasBelt: true, belt: false }), 'пояс изменён');

  // Default selection prefers full roof after failed direct with hasBelt && belt && A=100
  const idealHouse = structuredClone(data.houses[0]);
  idealHouse.id = '471-h09';
  idealHouse.jobs[0].trials[2].a = 100;
  idealHouse.jobs[0].trials[2].facts = { ...idealHouse.jobs[0].trials[2].facts, hasBelt: true, belt: true };
  assert.deepEqual(
    state.pickDefaultSelection({ ...data, houses: [data.houses[0], idealHouse] }),
    { houseId: '471-h09', jobId: 'roof', methodId: 'customer' }
  );
});

test('buildGallery copies UI, gf8 viewport/patch and studio without touching existing data.json', async () => {
  const { build } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf82gal-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const studio = path.join(tmpDir, 'studio.html');
    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(studio, '<!doctype html><title>Stub</title>');
    const sentinel = JSON.stringify({ sentinel: 'keep-gf82-data' });
    fs.writeFileSync(path.join(outDir, 'data.json'), sentinel);

    build.buildGallery({ out: outDir, studio });
    assert.ok(fs.existsSync(path.join(outDir, 'index.html')));
    assert.ok(fs.existsSync(path.join(outDir, 'app.mjs')));
    assert.ok(fs.existsSync(path.join(outDir, 'patch.mjs')));
    assert.ok(fs.existsSync(path.join(outDir, 'viewport.mjs')));
    assert.ok(fs.existsSync(path.join(outDir, 'studio/index.html')));
    assert.equal(fs.readFileSync(path.join(outDir, 'data.json'), 'utf8'), sentinel);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

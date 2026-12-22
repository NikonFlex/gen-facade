import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadModules() {
  const base = path.join(ROOT, 'tools/hybrid/gf8/gallery');
  const patch = await import(pathToFileURL(path.join(base, 'patch.mjs')).href);
  const schema = await import(pathToFileURL(path.join(base, 'schema.mjs')).href);
  const state = await import(pathToFileURL(path.join(base, 'state.mjs')).href);
  const build = await import(pathToFileURL(path.join(base, 'build.mjs')).href);
  return { patch, schema, state, build };
}

test('computePatch and applyPatch round-trip input/yard changes, deletions, and whole fixed/decor', async () => {
  const { patch } = await loadModules();
  const base = {
    version: '2.5',
    input: {
      theme: 3,
      material: 'plaster',
      oldFlag: true,
      decor: { items: [1, 2], forbid: [] },
      fixed: [[{ u: 1.5, width: 1.2, b: 0.9, t: 2.2, kind: 'window' }]],
    },
    yard: { garden: '0', plot: 2, temp: 5 },
    camera: [0.8, 0.3, 0.9],
    focus: true,
  };
  const next = structuredClone(base);
  next.input.theme = 7;
  delete next.input.oldFlag;
  next.input.decor.items.push(9);
  next.input.fixed[0][0].width = 1.5;
  next.yard.garden = '3';
  delete next.yard.temp;

  const p = patch.computePatch(base, next);
  assert.deepEqual(p.input.del, ['oldFlag']);
  assert.equal(p.input.set.theme, 7);
  assert.deepEqual(p.input.set.decor, next.input.decor);
  assert.deepEqual(p.input.set.fixed, next.input.fixed);
  assert.equal(p.yard.set.garden, '3');
  assert.deepEqual(p.yard.del, ['temp']);

  // Original base must remain untouched
  assert.equal(base.input.theme, 3);
  assert.equal(base.input.oldFlag, true);

  const restored = patch.applyPatch(base, p);
  assert.deepEqual(restored.input, next.input);
  assert.deepEqual(restored.yard, next.yard);

  // No-op returns empty patch
  assert.deepEqual(patch.computePatch(base, structuredClone(base)), {});
});

test('state handles #h09/theme_7 hash, default selection prefers theme_7, and picks first working house', async () => {
  const { state } = await loadModules();
  const data = {
    actions: [
      { id: 'only_ref', family: 'roof', label: 'Только отказ', coverage: 0 },
      { id: 'theme_7', family: 'palette', label: 'Тема 7', coverage: 1 },
    ],
    houses: [
      {
        id: 'h01',
        entries: {
          only_ref: { ok: false, changed: false, reason: 'inapplicable' },
          theme_7: { ok: false, changed: false, reason: 'no-effect' },
        },
      },
      {
        id: 'h09',
        entries: {
          only_ref: { ok: false, changed: false, reason: 'geom-fail' },
          theme_7: { ok: true, changed: true, reason: '', patch: { input: { set: { theme: 7 }, del: [] } } },
        },
      },
    ],
  };

  assert.deepEqual(state.parseHash('#h09/theme_7', data), { houseId: 'h09', actionId: 'theme_7' });
  assert.equal(state.formatHash('h09', 'theme_7'), '#h09/theme_7');
  assert.deepEqual(state.pickDefaultSelection(data), { houseId: 'h09', actionId: 'theme_7' });
  assert.equal(state.pickHouseForAction(data, 'theme_7'), 'h09');
  assert.equal(state.pickHouseForAction(data, 'only_ref'), 'h01');
  // Preserve current house when action works on it
  assert.equal(state.pickHouseForAction(data, 'theme_7', 'h09'), 'h09');
  // Fall back to first working house when current house does not work
  assert.equal(state.pickHouseForAction(data, 'theme_7', 'h01'), 'h09');
});

test('schema translates families and clarifies reasons including unchanged-input', async () => {
  const { schema } = await loadModules();
  assert.equal(schema.formatFamilyRu('palette'), 'Палитра');
  assert.equal(schema.formatFamilyRu('roof'), 'Кровля');
  assert.equal(schema.isSameOptionReason('unchanged-input'), true);
  assert.equal(schema.isSameOptionReason('геометрия'), false);
  assert.match(schema.formatReasonRu('unchanged-input'), /не отказ/i);
  assert.match(schema.formatReasonRu('потерян applied код'), /коды деталей/i);
  assert.match(schema.formatReasonRu('оси не совпали'), /соосность/i);
});

test('buildGallery creates compact data.json with patches only for changed entries and copies studio once', async () => {
  const { build } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8gal-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const studio = path.join(tmpDir, 'studio.html');
    fs.writeFileSync(studio, '<!doctype html><title>Stub</title>');

    const baseProject = { version: '2.5', input: { theme: 3 }, yard: { garden: '0' }, camera: [0, 0, 1], focus: true };
    const actions = [
      { id: 'theme_7', family: 'palette', label: 'Тема 7' },
      { id: 'noop', family: 'palette', label: 'Пусто' },
    ];
    const stats = {
      housesCount: 1,
      actionsCount: 2,
      workingActionsCount: 1,
      actionsCoverageGe24: 0,
      byFamily: { palette: { family: 'palette', totalActions: 2, workingActions: 1 } },
      actions: [
        { id: 'theme_7', family: 'palette', label: 'Тема 7', coverage: 1, refusedCount: 0, reasons: {} },
        { id: 'noop', family: 'palette', label: 'Пусто', coverage: 0, refusedCount: 1, reasons: { 'no-effect': 1 } },
      ],
    };
    const houseRows = [
      {
        id: 'h01',
        base: { hash: 'b0', signals: { living: 120, privateRays: 6, details: 10, garden: 2.0 } },
        rows: [
          { id: 'theme_7', family: 'palette', ok: true, changed: true, reason: '', hash: 'h1', signals: { living: 120, privateRays: 6, details: 10, garden: 2.0 } },
          { id: 'noop', family: 'palette', ok: true, changed: false, reason: 'no-effect', hash: 'b0', signals: {} },
        ],
      },
    ];

    const report = build.buildGalleryData({
      outDir,
      studioPath: studio,
      stats,
      houseRows,
      projectsById: { h01: { project: baseProject, title: 'h01 · Тест' } },
      actions,
      applyAction: (proj, act) => (act.id === 'theme_7' ? { ...structuredClone(proj), input: { theme: 7 } } : structuredClone(proj)),
    });

    assert.ok(fs.existsSync(path.join(outDir, 'index.html')));
    assert.ok(fs.existsSync(path.join(outDir, 'studio/index.html')));
    assert.ok(report.dataBytes > 0);
    const built = JSON.parse(fs.readFileSync(path.join(outDir, 'data.json'), 'utf8'));
    assert.equal(built.summary.workingActionsCount, 1);
    assert.deepEqual(built.houses[0].entries.theme_7.patch, { input: { set: { theme: 7 }, del: [] } });
    assert.equal(built.houses[0].entries.noop.patch, undefined);
    assert.equal(built.houses[0].entries.noop.reason, 'no-effect');
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

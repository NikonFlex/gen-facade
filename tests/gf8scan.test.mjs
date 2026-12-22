import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadModules() {
  const scan = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf8/scan.mjs')).href);
  const stats = await import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf8/stats.mjs')).href);
  return { scan, stats };
}

function makeFakeDeps(overrides = {}) {
  const baseProject = { version: '2.5', input: { width: 10, depth: 8, material: 'plaster' } };
  const actions = [
    { id: 'mat_brick', family: 'material', label: 'Кирпич' },
    { id: 'mat_same', family: 'material', label: 'Тот же материал' },
    { id: 'win_bad', family: 'windows', label: 'Неприменимое окно' },
    { id: 'roof_noop', family: 'roof', label: 'Без эффекта' },
  ];
  const ctx = { project: baseProject, base: { hash: 'base_h', signals: { light: 100 } } };
  return {
    actions,
    applyAction(project, action) {
      if (overrides.applyAction) return overrides.applyAction(project, action);
      if (action.id === 'win_bad') throw new Error('нет целевого окна');
      if (action.id === 'mat_same') return structuredClone(project);
      if (action.id === 'roof_noop') return { ...structuredClone(project), tag: 'noop' };
      return { ...structuredClone(project), input: { ...project.input, material: 'brick' } };
    },
    createContext: () => ctx,
    evaluate(_ctx, project) {
      if (project.tag === 'noop') {
        return { ok: true, reason: 'no-effect', changed: false, hash: 'base_h', ms: 0.4, signals: { light: 100 } };
      }
      return {
        ok: true,
        reason: '',
        changed: true,
        hash: `h_${project.input.material}`,
        ms: 1.5,
        signals: { light: 100 },
      };
    },
  };
}

test('scanHouse classifies inapplicable, unchanged-input, evaluates changed, skips on resume, and rethrows bugs', async () => {
  const { scan } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8scan-'));
  try {
    const outDir = path.join(tmpDir, 'rows');
    const deps = makeFakeDeps();

    const r1 = scan.scanHouse('h01', { lib: {}, house: { id: 'h01' }, outDir, ...deps });
    assert.equal(r1.skipped, false);
    const saved = JSON.parse(fs.readFileSync(path.join(outDir, 'h01.json'), 'utf8'));
    assert.equal(saved.id, 'h01');
    assert.deepEqual(saved.actionIds, deps.actions.map((a) => a.id));
    assert.equal(saved.rows.length, 4);

    // No raw project or svg leaked
    const rawText = JSON.stringify(saved);
    assert.equal(rawText.includes('"project"'), false);
    assert.equal(rawText.includes('<svg'), false);

    const byId = Object.fromEntries(saved.rows.map((r) => [r.id, r]));
    assert.equal(byId.mat_brick.ok, true);
    assert.equal(byId.mat_brick.changed, true);
    assert.equal(byId.mat_same.reason, 'unchanged-input');
    assert.equal(byId.win_bad.reason, 'inapplicable');
    assert.equal(byId.roof_noop.reason, 'no-effect');

    // Resume skips matching file
    const r2 = scan.scanHouse('h01', { lib: {}, house: { id: 'h01' }, outDir, ...deps });
    assert.equal(r2.skipped, true);

    // Stale actionIds triggers version mismatch error
    const otherDeps = { ...deps, actions: [...deps.actions, { id: 'extra', family: 'roof', label: 'X' }] };
    assert.throws(
      () => scan.scanHouse('h01', { lib: {}, house: { id: 'h01' }, outDir, ...otherDeps }),
      /version|actionIds|mismatch/i
    );

    // Programming error (TypeError) MUST NOT be swallowed
    const buggyDeps = makeFakeDeps({
      applyAction() {
        throw new TypeError('bug in applyAction');
      },
    });
    assert.throws(
      () => scan.scanHouse('h02', { lib: {}, house: { id: 'h02' }, outDir, ...buggyDeps }),
      TypeError
    );
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('computeStats enforces strict 48-house completeness and summarizes families, coverage and refusals', async () => {
  const { scan, stats } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8stats-'));
  try {
    const outDir = path.join(tmpDir, 'rows');
    const deps = makeFakeDeps();

    // Only 47 houses -> must fail strict completeness
    for (let i = 1; i <= 47; i++) {
      const hid = `h${String(i).padStart(2, '0')}`;
      scan.scanHouse(hid, { lib: {}, house: { id: hid }, outDir, ...deps });
    }
    assert.throws(() => stats.computeStats(outDir, deps.actions), /48/);

    // Add 48th house -> succeeds
    scan.scanHouse('h48', { lib: {}, house: { id: 'h48' }, outDir, ...deps });
    const summary = stats.computeStats(outDir, deps.actions);

    assert.equal(summary.housesCount, 48);
    assert.equal(summary.actionsCount, 4);
    assert.equal(summary.workingActionsCount, 1);
    assert.equal(summary.actionsCoverageGe24, 1);
    assert.equal(summary.reasons['unchanged-input'], 48);
    assert.equal(summary.reasons.inapplicable, 48);
    assert.equal(summary.reasons['no-effect'], 48);
    assert.equal(summary.byFamily.material.workingActions, 1);
    assert.equal(summary.byFamily.windows.workingActions, 0);
    assert.equal(summary.uniqueHashes.min, 1);
    assert.equal(summary.uniqueHashes.max, 1);

    const mat = summary.actions.find((a) => a.id === 'mat_brick');
    assert.equal(mat.coverage, 48);
    assert.equal(mat.changedCount, 48);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('scanHouse rejects broken evaluate payloads without swallowing them', async () => {
  const { scan } = await loadModules();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8scan-bad-'));
  try {
    const outDir = path.join(tmpDir, 'rows');
    const badEvalCases = [
      { ok: 'yes', changed: true, hash: 'h1', ms: 1, signals: {} },
      { ok: true, changed: 1, hash: 'h1', ms: 1, signals: {} },
      { ok: true, changed: true, hash: '', ms: 1, signals: {} },
      { ok: true, changed: true, hash: 'base_h', ms: 1, signals: {} },
      { ok: true, changed: false, hash: 'base_h', ms: NaN, signals: {} },
      { ok: true, changed: false, hash: 'base_h', ms: 1, signals: null },
    ];
    for (const [idx, badRes] of badEvalCases.entries()) {
      const deps = { ...makeFakeDeps(), evaluate: () => badRes };
      assert.throws(
        () => scan.scanHouse(`h${String(idx + 1).padStart(2, '0')}`, { lib: {}, house: {}, outDir, ...deps }),
        TypeError
      );
    }
    // Refusal (!ok) with signals: null and hash: '' MUST be accepted and stored as {}
    const refDeps = {
      ...makeFakeDeps(),
      evaluate: () => ({ ok: false, reason: 'geom-fail', changed: false, hash: '', ms: 0.7, signals: null }),
    };
    scan.scanHouse('h99', { lib: {}, house: { id: 'h99' }, outDir, ...refDeps });
    const h99 = JSON.parse(fs.readFileSync(path.join(outDir, 'h99.json'), 'utf8'));
    assert.equal(h99.rows[0].ok, false);
    assert.equal(h99.rows[0].reason, 'geom-fail');
    assert.deepEqual(h99.rows[0].signals, {});
    assert.equal(typeof scan.InapplicableError, 'function');
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('computeStats rejects corrupted house ids, filenames, duplicates, families, bools and hashes', async () => {
  const { scan, stats } = await loadModules();
  const makeFull = () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8stats-bad-'));
    const rowsDir = path.join(dir, 'rows');
    const deps = makeFakeDeps();
    for (let i = 1; i <= 48; i++) {
      const hid = `h${String(i).padStart(2, '0')}`;
      scan.scanHouse(hid, { lib: {}, house: { id: hid }, outDir: rowsDir, ...deps });
    }
    return { dir, rowsDir, actions: deps.actions };
  };
  const cases = [
    {
      name: 'wrong filename',
      mutate: (r) => fs.renameSync(path.join(r, 'h48.json'), path.join(r, 'z99.json')),
      re: /h01.*h48|expected.*file/i,
    },
    {
      name: 'id mismatch',
      mutate: (r) => {
        const p = path.join(r, 'h01.json');
        const d = JSON.parse(fs.readFileSync(p, 'utf8'));
        d.id = 'h02';
        fs.writeFileSync(p, JSON.stringify(d));
      },
      re: /id mismatch/i,
    },
    {
      name: 'duplicate row id',
      mutate: (r) => {
        const p = path.join(r, 'h01.json');
        const d = JSON.parse(fs.readFileSync(p, 'utf8'));
        d.rows[1].id = d.rows[0].id;
        fs.writeFileSync(p, JSON.stringify(d));
      },
      re: /duplicate|mismatch/i,
    },
    {
      name: 'wrong family',
      mutate: (r) => {
        const p = path.join(r, 'h01.json');
        const d = JSON.parse(fs.readFileSync(p, 'utf8'));
        d.rows[0].family = 'roof';
        fs.writeFileSync(p, JSON.stringify(d));
      },
      re: /family/i,
    },
    {
      name: 'non-bool ok',
      mutate: (r) => {
        const p = path.join(r, 'h01.json');
        const d = JSON.parse(fs.readFileSync(p, 'utf8'));
        d.rows[0].ok = 1;
        fs.writeFileSync(p, JSON.stringify(d));
      },
      re: /boolean/i,
    },
    {
      name: 'changed hash equals base hash',
      mutate: (r) => {
        const p = path.join(r, 'h01.json');
        const d = JSON.parse(fs.readFileSync(p, 'utf8'));
        d.rows[0].hash = d.base.hash;
        fs.writeFileSync(p, JSON.stringify(d));
      },
      re: /hash/i,
    },
  ];
  for (const c of cases) {
    const { dir, rowsDir, actions } = makeFull();
    try {
      c.mutate(rowsDir);
      assert.throws(() => stats.computeStats(rowsDir, actions), c.re, c.name);
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  }
});

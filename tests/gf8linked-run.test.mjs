import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadRunner() {
  return import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf8/linked/run.mjs')).href);
}

function makeBaseProject(roof = 'flat') {
  return {
    version: '2.5',
    input: { roof, material: 'plaster', secondary: 'none', rise: 0.4, theme: 3 },
    yard: { garden: '0' },
  };
}

function makeDeps(baseProject, optionsFn, inspectFn) {
  return {
    lib: {},
    house: { id: 'h01' },
    expectedBaseHash: 'base_hash_1',
    createContext: () => ({ project: baseProject, base: { hash: 'base_hash_1', signals: {} } }),
    options: optionsFn,
    inspectOption: inspectFn,
  };
}

test('computeTargets returns the 3 other roofs plus wood', async () => {
  const { computeTargets } = await loadRunner();
  assert.deepEqual(computeTargets('flat'), ['shed', 'hip', 'gable', 'wood']);
  assert.deepEqual(computeTargets('gable'), ['flat', 'shed', 'hip', 'wood']);
  assert.throws(() => computeTargets('unknown'), /roof/i);
});

test('runHouse stops after direct when ok&&met, otherwise evaluates variants and selects clean then fewest changes', async () => {
  const { runHouse } = await loadRunner();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8linked-ok-'));
  try {
    const outDir = path.join(tmpDir, 'rows');
    const base = makeBaseProject('flat');

    const optionsFn = (proj, target) => {
      if (target === 'shed') {
        // Direct succeeds -> should NOT run second option
        return [
          { name: 'direct', project: { ...structuredClone(proj), input: { ...proj.input, roof: 'shed' } } },
          { name: 'extra', project: { ...structuredClone(proj), input: { ...proj.input, roof: 'shed', rise: 0.9 } } },
        ];
      }
      if (target === 'hip') {
        // Direct fails; dirty_1 has 1 change, clean_2 has 2 changes, dirty_0 has 1 change -> clean_2 wins!
        return [
          { name: 'direct', project: { ...structuredClone(proj), input: { ...proj.input, roof: 'hip' } } },
          { name: 'dirty_1', project: { ...structuredClone(proj), input: { ...proj.input, roof: 'hip', rise: 1.2 } } },
          { name: 'clean_2', project: { ...structuredClone(proj), input: { ...proj.input, roof: 'hip', rise: 1.4, theme: 4 } } },
        ];
      }
      if (target === 'gable') {
        // All fail -> winner null, project null
        return [
          { name: 'direct', project: { ...structuredClone(proj), input: { ...proj.input, roof: 'gable' } } },
        ];
      }
      // wood: tie on clean -> fewest changed fields wins
      return [
        { name: 'direct', project: { ...structuredClone(proj), input: { ...proj.input, secondary: 'wood' } } },
        { name: 'clean_3', project: { ...structuredClone(proj), input: { ...proj.input, secondary: 'wood', theme: 5, rise: 0.6 } } },
        { name: 'clean_2', project: { ...structuredClone(proj), input: { ...proj.input, secondary: 'wood', theme: 5 } } },
      ];
    };

    const inspectFn = (_ctx, proj, target) => {
      if (target === 'shed') {
        return { ok: true, reason: '', met: true, clean: true, hash: 'h_shed', signals: {}, facts: {} };
      }
      if (target === 'hip') {
        if (proj.input.rise === 0.4) return { ok: false, reason: 'slope', met: false, clean: false, hash: '', signals: null, facts: {} };
        if (proj.input.rise === 1.2) return { ok: true, reason: '', met: true, clean: false, hash: 'h_hip1', signals: {}, facts: {} };
        return { ok: true, reason: '', met: true, clean: true, hash: 'h_hip2', signals: {}, facts: {} };
      }
      if (target === 'gable') {
        return { ok: false, reason: 'no', met: false, clean: false, hash: '', signals: null, facts: {} };
      }
      if (proj.input.theme === 3) return { ok: false, reason: 'checks', met: false, clean: false, hash: '', signals: null, facts: {} };
      return { ok: true, reason: '', met: true, clean: true, hash: `h_wood_${proj.input.rise}`, signals: {}, facts: {} };
    };

    const res = runHouse('h01', { ...makeDeps(base, optionsFn, inspectFn), outDir });
    const saved = JSON.parse(fs.readFileSync(res.path, 'utf8'));
    assert.equal(saved.id, 'h01');
    assert.equal(saved.jobs.length, 4);

    const byTarget = Object.fromEntries(saved.jobs.map((j) => [j.target, j]));
    assert.equal(byTarget.shed.trials.length, 1);
    assert.equal(byTarget.shed.winner, 0);
    assert.equal(byTarget.shed.project.input.roof, 'shed');

    assert.equal(byTarget.hip.trials.length, 3);
    assert.equal(byTarget.hip.winner, 2); // clean_2 beats dirty_1
    assert.equal(byTarget.hip.trials[2].changedFields.length, 3);

    assert.equal(byTarget.gable.winner, null);
    assert.equal(byTarget.gable.project, null);

    assert.equal(byTarget.wood.winner, 2); // clean_2 (2 changes) beats clean_3 (3 changes)
    assert.equal(byTarget.wood.project.input.theme, 5);

    // Refuses to overwrite existing file
    assert.throws(() => runHouse('h01', { ...makeDeps(base, optionsFn, inspectFn), outDir }), /exists/i);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('runHouse fails strictly on hash mismatch, missing direct, >5 options, or missing ok/met/clean', async () => {
  const { runHouse } = await loadRunner();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8linked-bad-'));
  try {
    const base = makeBaseProject('flat');
    const okDirect = (p) => [{ name: 'direct', project: structuredClone(p) }];
    const okInspect = () => ({ ok: true, reason: '', met: true, clean: true, hash: 'h', signals: {}, facts: {} });

    // Base hash mismatch
    assert.throws(
      () => runHouse('h01', { ...makeDeps(base, okDirect, okInspect), expectedBaseHash: 'other', outDir: path.join(tmpDir, '1') }),
      /hash/i
    );

    // Missing or empty expectedBaseHash
    assert.throws(
      () => runHouse('h01', { ...makeDeps(base, okDirect, okInspect), expectedBaseHash: '', outDir: path.join(tmpDir, '1b') }),
      /expectedBaseHash|hash/i
    );
    assert.throws(
      () => runHouse('h01', { ...makeDeps(base, okDirect, okInspect), expectedBaseHash: undefined, outDir: path.join(tmpDir, '1c') }),
      /expectedBaseHash|hash/i
    );

    // Missing direct as first option
    assert.throws(
      () => runHouse('h01', { ...makeDeps(base, (p) => [{ name: 'variant', project: p }], okInspect), outDir: path.join(tmpDir, '2') }),
      /direct/i
    );

    // More than 5 options
    assert.throws(
      () => runHouse('h01', {
        ...makeDeps(base, (p) => [
          { name: 'direct', project: p },
          { name: 'v1', project: p },
          { name: 'v2', project: p },
          { name: 'v3', project: p },
          { name: 'v4', project: p },
          { name: 'v5', project: p },
        ], okInspect),
        outDir: path.join(tmpDir, '3'),
      }),
      /5/
    );

    // Missing boolean clean field
    assert.throws(
      () => runHouse('h01', {
        ...makeDeps(base, okDirect, () => ({ ok: true, reason: '', met: true, hash: 'h', signals: {}, facts: {} })),
        outDir: path.join(tmpDir, '4'),
      }),
      TypeError
    );
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

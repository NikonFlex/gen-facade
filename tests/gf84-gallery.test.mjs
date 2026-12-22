import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';
import { buildGallery } from '../tools/hybrid/gf84/gallery/build.mjs';

function makeSampleData() {
  const proj = { version: '2.5', input: { roof: 'flat', theme: 3 }, yard: { garden: '0' }, camera: [0, 0, 1], focus: true };
  return {
    summary: {
      prior: { n: 2, full: 0, s: 50.0, a: 80.0 },
      rise: { n: 2, full: 0, s: 50.0, a: 80.0 },
      vent: { n: 2, full: 1, s: 75.0, a: 85.0 },
      tint: { n: 2, full: 1, s: 75.0, a: 90.0 },
    },
    houses: [
      {
        id: '471-h02',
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
            rules: [],
          },
        ],
        picks: { prior: 0, rise: 0, vent: 0, tint: 0 },
      },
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
            rules: [],
          },
          {
            label: 'Смена парапета и вентиляции',
            ok: true,
            reason: '',
            strictReason: '',
            issues: [],
            exception: 'vent',
            evidence: { flow: null, lost: [127, 128], note: 'Вентиляция перенесена' },
            fields: ['input.roof', 'input.gf84Vent'],
            patch: { input: { set: { roof: 'gable', gf84Vent: 1 }, del: [] } },
            s: 100,
            a: 83.3,
            signals: { living: 150, garden: 'Скандинавский' },
            facts: { roof: 'gable', delta: 0.12, hasBelt: false, belt: true },
            rules: [],
          },
        ],
        picks: { prior: 0, rise: 0, vent: 1, tint: 1 },
      },
    ],
  };
}

test('GF8.4 buildGallery adapts GF8.3 modules, preserves data.json, and removes agent UI', async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf84gal-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const studio = path.join(tmpDir, 'studio.html');
    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(studio, '<!doctype html><title>GF8.4 Studio Stub</title>');
    const sentinel = JSON.stringify({ sentinel: 'keep-gf84-data' });
    fs.writeFileSync(path.join(outDir, 'data.json'), sentinel);

    buildGallery({ out: outDir, studio });

    assert.equal(fs.readFileSync(path.join(outDir, 'data.json'), 'utf8'), sentinel);
    assert.ok(fs.existsSync(path.join(outDir, 'studio/index.html')));

    for (const name of ['schema.mjs', 'state.mjs', 'app.mjs']) {
      execFileSync(process.execPath, ['--check', path.join(outDir, name)]);
    }

    const html = fs.readFileSync(path.join(outDir, 'index.html'), 'utf8');
    assert.match(html, /Исходный дом/);
    assert.match(html, /Выбранный вариант/);
    assert.match(html, /Студия 3\.7 · опыт GF8\.4/);
    assert.doesNotMatch(html, /Агентная проба/);

    const schema = await import(pathToFileURL(path.join(outDir, 'schema.mjs')).href);
    const state = await import(pathToFileURL(path.join(outDir, 'state.mjs')).href);
    const data = makeSampleData();

    assert.equal(schema.METHODS.map((m) => m.id).join(','), 'prior,rise,vent,tint');
    assert.equal(schema.METHODS[0].label, '1. GF8.3');
    assert.equal(schema.METHODS[1].label, '2. + Подъём');
    assert.equal(schema.METHODS[2].label, '3. + Вентиляция');
    assert.equal(schema.METHODS[3].label, '4. + Цвет входа');
    assert.match(schema.EXCEPTION_LABELS.vent, /парапет.*вентиляцион/i);
    assert.match(schema.formatFieldRu('input.gf84Vent'), /вентиляция/i);
    assert.match(schema.formatFieldRu('input.gf84Tint'), /цвет входа/i);
    assert.equal(schema.validateData(data).houses.length, 2);

    assert.deepEqual(state.pickDefaultSelection(data), { houseId: '471-h01', mode: 'vent' });
    assert.deepEqual(state.parseHash('#471-h01/vent', data), { houseId: '471-h01', mode: 'vent' });
    assert.deepEqual(state.parseHash('#471-h01/tint', data), { houseId: '471-h01', mode: 'tint' });
    assert.equal(state.hasAgents(data.houses[1]), false);
    assert.deepEqual(
      state.filterHouses(data, { filter: 'vent_win', query: '' }).map((h) => h.id),
      ['471-h01']
    );
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

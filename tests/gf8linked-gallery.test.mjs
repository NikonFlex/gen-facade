import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadLinkedGallery() {
  return import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf8/linked/gallery.mjs')).href);
}

test('buildLinkedGallery renders clean Russian notes without raw codes and preserves house selection on action switch', async () => {
  const { buildLinkedGallery } = await loadLinkedGallery();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8lg-ru-'));
  try {
    const outDir = path.join(tmpDir, 'web');
    const studio = path.join(tmpDir, 'studio.html');
    fs.writeFileSync(studio, '<!doctype html><title>Stub</title>');

    const baseProject = {
      version: '2.5',
      input: { roof: 'flat', rise: 0.4, secondary: 'none' },
      yard: { garden: '0' },
      camera: [0, 0, 1],
      focus: true,
    };
    const shedProject = { ...structuredClone(baseProject), input: { roof: 'shed', rise: 0.4, secondary: 'none' } };
    const hipProject = { ...structuredClone(baseProject), input: { roof: 'hip', rise: 1.2, secondary: 'none' } };

    const linkedRows = [
      {
        id: 'h01',
        base: { hash: 'b0', signals: { living: 120, privateRays: 6, applied: [1, 2], garden: 'Скандинавский' } },
        jobs: [
          {
            target: 'shed',
            trials: [
              { name: 'direct', ok: true, reason: '', met: true, clean: true, hash: 'h1', signals: { living: 120, privateRays: 6, applied: [1, 2], garden: 'Скандинавский' }, facts: { checksCount: 0 }, changedFields: ['input.roof'] },
            ],
            winner: 0,
            project: shedProject,
          },
          {
            target: 'hip',
            trials: [
              { name: 'direct', ok: false, reason: 'compat_decor', met: false, clean: false, hash: '', signals: null, facts: {}, changedFields: ['input.roof'] },
              { name: 'compound', ok: true, reason: '', met: true, clean: false, hash: 'h2', signals: { living: 120, privateRays: 6, applied: [1, 2], checks: [1, 0, 0], garden: 'Скандинавский' }, facts: { checksCount: 1 }, changedFields: ['input.gableForm', 'input.order', 'input.fold', 'input.roof'] },
            ],
            winner: 1,
            project: hipProject,
          },
          {
            target: 'gable',
            trials: [
              { name: 'direct', ok: false, reason: 'compat_decor', met: false, clean: false, hash: '', signals: null, facts: {}, changedFields: ['input.roof'] },
              { name: 'alt', ok: false, reason: 'outlets < base; applied mismatch', met: false, clean: false, hash: '', signals: null, facts: {}, changedFields: ['input.roof', 'input.rise'] },
            ],
            winner: null,
            project: null,
          },
          {
            target: 'wood',
            trials: [
              { name: 'direct', ok: true, reason: '', met: false, clean: true, hash: 'h3', signals: {}, facts: {}, changedFields: ['input.secondary'] },
            ],
            winner: null,
            project: null,
          },
        ],
      },
    ];

    const report = buildLinkedGallery({
      outDir,
      studioPath: studio,
      linkedRows,
      projectsById: { h01: { project: baseProject, title: 'h01 · Тест' } },
    });

    assert.equal(report.directOk, 1);
    assert.equal(report.linkedOk, 2);
    assert.equal(report.totalJobs, 4);

    const html = fs.readFileSync(path.join(outDir, 'index.html'), 'utf8');
    assert.match(html, /Зависимые правки/);
    assert.match(html, /Сначала проверяем просьбу напрямую\. При неудаче меняем связанные детали и повторно проверяем дом\./);

    assert.match(html, /Исследовательские варианты\. Проекты требуют архитектурной проверки\./);

    const appJs = fs.readFileSync(path.join(outDir, 'app.mjs'), 'utf8');
    assert.match(appJs, /Сразу \$\{s\.directOk\}\/\$\{s\.totalJobs\}/);
    assert.match(appJs, /С учётом доработок \$\{s\.linkedOk\}\/\$\{s\.totalJobs\}/);
    assert.match(appJs, /const houseId = state\.houseId \|\| pickHouseForAction/);
    assert.match(appJs, /\$\{a\.coverage\}\/\$\{a\.coverage \+ a\.refusedCount\}/);
    assert.match(appJs, /action\.coverage \+ action\.refusedCount/);

    const built = JSON.parse(fs.readFileSync(path.join(outDir, 'data.json'), 'utf8'));
    const e = built.houses[0].entries;

    // No raw technical tokens in user-facing notes
    for (const tid of ['shed', 'hip', 'gable', 'wood']) {
      const note = e[tid].note;
      assert.doesNotMatch(note, /\bchecks\b|\binput\.|\bcompat_decor\b|\bapplied\b|\boutlets\b/);
    }
    // Wood direct.ok && !met explains entry zone
    assert.match(e.wood.note, /Покрытие не выделило зону входа/);
    // Single wood attempt must not claim other attempts
    assert.doesNotMatch(e.wood.note, /Последняя попытка/);
    // Gable with 2 failures shows first AND ALL reasons of last attempt
    assert.match(e.gable.note, /несовместимые детали фасада/);
    assert.match(e.gable.note, /Меньше выпусков водостока/);
    assert.match(e.gable.note, /изменился состав деталей фасада/);
    // Hip shows compound wording, exact Russian field labels, and inherited window remarks
    assert.match(e.hip.note, /Сработала составная вальма\./);
    assert.match(e.hip.note, /конструкция скатов/);
    assert.match(e.hip.note, /ориентир композиции/);
    assert.match(e.hip.note, /излом скатов/);
    assert.match(e.hip.note, /Унаследованные замечания по окнам/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

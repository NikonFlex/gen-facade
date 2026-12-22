import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadBundleGallery() {
  return import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf8/linked/bundleGallery.mjs')).href);
}

test('addBundleCard updates data.json, index.html and app.mjs idempotently with full/partial/none split', async () => {
  const { addBundleCard } = await loadBundleGallery();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8bg-'));
  try {
    const webDir = path.join(tmpDir, 'web');
    const bundleDir = path.join(tmpDir, 'bundle');
    fs.mkdirSync(webDir, { recursive: true });
    fs.mkdirSync(bundleDir, { recursive: true });

    const baseProject = {
      version: '2.5',
      input: { roof: 'flat', secondary: 'none', finish: 'base' },
      yard: { garden: '0' },
    };
    const fullProject = {
      ...structuredClone(baseProject),
      input: { roof: 'hip', secondary: 'wood', finish: 'entry' },
    };
    const partialProject = {
      ...structuredClone(baseProject),
      input: { roof: 'shed', secondary: 'none', finish: 'base' },
    };

    const webData = {
      summary: { housesCount: 3, totalJobs: 12, directOk: 2, linkedOk: 5, label: 'Сразу 2/12 · С учётом доработок 5/12' },
      families: ['roof', 'secondary'],
      actions: [
        { id: 'flat', family: 'roof', label: 'Плоская крыша', coverage: 0, refusedCount: 0, reasons: {} },
        { id: 'wood', family: 'secondary', label: 'Деревянный акцент', coverage: 1, refusedCount: 2, reasons: {} },
      ],
      houses: [
        { id: 'h01', title: 'h01', base: { project: baseProject, signals: {} }, entries: {} },
        { id: 'h02', title: 'h02', base: { project: baseProject, signals: {} }, entries: {} },
        { id: 'h03', title: 'h03', base: { project: baseProject, signals: {} }, entries: {} },
      ],
    };
    fs.writeFileSync(path.join(webDir, 'data.json'), JSON.stringify(webData));
    fs.writeFileSync(
      path.join(webDir, 'schema.mjs'),
      'export const FAMILY_LABELS = Object.freeze({\n  roof: \'Кровля\',\n});\n'
    );
    fs.writeFileSync(
      path.join(webDir, 'index.html'),
      '<div id="heroStats"></div><p class="task-line">Сначала проверяем просьбу напрямую.</p>'
    );
    fs.writeFileSync(
      path.join(webDir, 'app.mjs'),
      `function renderStats() { el('heroStats').innerHTML = ''; }\nfunction renderStage() {\n  badge.textContent = 'Изменило проект';\n  afterBadge.textContent = 'Применено';\n  afterBadge.textContent = 'Исходник сохранён';\n  renderMetrics(el('afterMetrics'), afterSignals, house.base.signals);\n}`
    );

    // h01: FULL (goals=2)
    fs.writeFileSync(
      path.join(bundleDir, 'h01.json'),
      JSON.stringify({
        id: 'h01',
        candidates: [
          { roof: 'hip', wood: true, ok: true, reason: '', goals: 2, score: 5, checks: [0, 0, 0], covered: true, fields: ['input.roof', 'input.secondary', 'input.finish'], hash: 'f1' },
        ],
        winner: 0,
        project: fullProject,
      })
    );
    // h02: PARTIAL (goals=1, only shed roof, combo failed)
    fs.writeFileSync(
      path.join(bundleDir, 'h02.json'),
      JSON.stringify({
        id: 'h02',
        candidates: [
          { roof: 'shed', wood: false, ok: true, reason: '', goals: 1, score: 3, checks: [1, 0, 0], covered: false, fields: ['input.roof'], hash: 'p1' },
          { roof: 'shed', wood: true, ok: false, reason: 'потерян эффект деревянного акцента у входа', goals: 0, score: 0, checks: [], covered: false, fields: ['input.roof', 'input.secondary'], hash: '' },
        ],
        winner: 0,
        project: partialProject,
      })
    );
    // h03: NONE (winner null)
    fs.writeFileSync(
      path.join(bundleDir, 'h03.json'),
      JSON.stringify({
        id: 'h03',
        candidates: [
          { roof: 'gable', wood: true, ok: false, reason: 'отказ проверки', goals: 0, score: 0, checks: [], covered: false, fields: ['input.roof'], hash: '' },
        ],
        winner: null,
        project: null,
      })
    );

    const r1 = addBundleCard({ webDir, bundleDir });
    assert.equal(r1.fullOk, 1);
    assert.equal(r1.partialOk, 1);
    assert.equal(r1.totalHouses, 3);

    // Re-run -> idempotent (no duplicate bundle card!)
    const r2 = addBundleCard({ webDir, bundleDir });
    assert.equal(r2.fullOk, 1);

    const data = JSON.parse(fs.readFileSync(path.join(webDir, 'data.json'), 'utf8'));
    const bundleActions = data.actions.filter((a) => a.id === 'bundle');
    assert.equal(bundleActions.length, 1);
    assert.equal(bundleActions[0].label, 'Дерево у входа и новая крыша');
    // Left button coverage MUST count ONLY full results (1/3, not 2/3!)
    assert.equal(bundleActions[0].coverage, 1);
    assert.equal(bundleActions[0].refusedCount, 2);

    const h01Entry = data.houses[0].entries.bundle;
    assert.equal(h01Entry.bundleStatus, 'full');
    assert.deepEqual(h01Entry.bundleMetrics, { goals: 2, score: 5, checks: 0, covered: true });
    assert.ok(h01Entry.patch);
    assert.match(h01Entry.note, /Выполнены оба условия/);
    assert.match(h01Entry.note, /выпуски есть на всех нижних кромках \(приближённо\)/);

    const h02Entry = data.houses[1].entries.bundle;
    assert.equal(h02Entry.bundleStatus, 'partial');
    assert.deepEqual(h02Entry.bundleMetrics, { goals: 1, score: 3, checks: 1, covered: false });
    assert.match(h02Entry.note, /частично/i);
    assert.match(h02Entry.note, /потерян эффект деревянного акцента у входа/);
    assert.match(h02Entry.note, /Замечания по окнам: 1|замечаний по окнам: 1|замечания по окнам \(1\)/i);

    const h03Entry = data.houses[2].entries.bundle;
    assert.equal(h03Entry.bundleStatus, 'none');
    assert.deepEqual(h03Entry.bundleMetrics, { goals: 0, score: 0, checks: null, covered: null });
    assert.equal(h03Entry.patch, undefined);
    assert.match(h03Entry.note, /откат|исходный дом сохранён/i);

    const html = fs.readFileSync(path.join(webDir, 'index.html'), 'utf8');
    const expectedHdr = 'Первые пять команд проверяем прямо и после доработки. Для двойной просьбы отдельно считаем дома, где выполнены оба пожелания. Исследовательские варианты требуют архитектурной проверки.';
    assert.equal(html.split(expectedHdr).length - 1, 1);

    const schema = fs.readFileSync(path.join(webDir, 'schema.mjs'), 'utf8');
    assert.equal(schema.split("combo: 'Составная просьба'").length - 1, 1);

    const app = fs.readFileSync(path.join(webDir, 'app.mjs'), 'utf8');
    assert.match(app, /entry\.bundleMetrics/);
    assert.match(app, /Оба пожелания/);
    assert.match(app, /Частично/);
    assert.match(app, /Полных заявок 1\/3|Полных заявок \$\{s\.bundleFullOk\}\/\$\{s\.housesCount\}/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

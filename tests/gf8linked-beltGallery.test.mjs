import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();

async function loadBeltGallery() {
  return import(pathToFileURL(path.join(ROOT, 'tools/hybrid/gf8/linked/beltGallery.mjs')).href);
}

test('addBeltCard adds 7th card idempotently with exact denominator, N/A notes, and critic/drain warnings', async () => {
  const { addBeltCard } = await loadBeltGallery();
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'gf8belt-'));
  try {
    const webDir = path.join(tmpDir, 'web');
    const beltDir = path.join(tmpDir, 'belt');
    fs.mkdirSync(webDir, { recursive: true });
    fs.mkdirSync(beltDir, { recursive: true });

    const baseBeltProj = { version: '2.5', input: { roof: 'flat', finish: 'base', secondary: 'none' }, yard: { garden: '0' } };
    const baseOtherProj = { version: '2.5', input: { roof: 'flat', finish: 'entry', secondary: 'none' }, yard: { garden: '0' } };
    const beltCandidate = { version: '2.5', input: { roof: 'flat', finish: 'belt', secondary: 'wood' }, yard: { garden: '0' } };

    const data = {
      summary: { housesCount: 3, totalJobs: 12, directOk: 2, linkedOk: 5 },
      families: ['roof', 'secondary', 'combo'],
      actions: [
        { id: 'wood', family: 'secondary', label: 'Деревянный акцент', coverage: 2, refusedCount: 1, reasons: {} },
        { id: 'bundle', family: 'combo', label: 'Дерево у входа и новая крыша', coverage: 1, refusedCount: 2, reasons: {} },
      ],
      houses: [
        {
          id: 'h01',
          title: 'h01',
          base: { project: baseBeltProj, signals: {} },
          entries: {
            wood: { ok: true, changed: true, note: 'Ок.', patch: { input: { set: { secondary: 'wood' }, del: [] } } },
            bundle: { ok: true, changed: true, bundleStatus: 'full', bundleMetrics: { goals: 2, score: 4, checks: 0, covered: false }, note: 'Оба.', patch: { input: { set: { secondary: 'wood', roof: 'hip' }, del: [] } } },
          },
        },
        {
          id: 'h21',
          title: 'h21',
          base: { project: baseBeltProj, signals: {} },
          entries: {
            wood: { ok: true, changed: true, note: 'Ок.', patch: { input: { set: { secondary: 'wood' }, del: [] } } },
            bundle: { ok: false, changed: false, bundleStatus: 'none', bundleMetrics: { goals: 0, score: 0, checks: null, covered: null }, note: 'Откат.' },
          },
        },
        {
          id: 'h02',
          title: 'h02',
          base: { project: baseOtherProj, signals: {} },
          entries: {
            wood: { ok: false, changed: false, note: 'Нет.' },
            bundle: { ok: false, changed: false, bundleStatus: 'none', note: 'Нет.' },
          },
        },
      ],
    };
    fs.writeFileSync(path.join(webDir, 'data.json'), JSON.stringify(data));
    fs.writeFileSync(path.join(webDir, 'index.html'), '<p class="task-line">Заголовок.</p>');
    fs.writeFileSync(
      path.join(webDir, 'app.mjs'),
      "if (changed) {\n  } else if (isSameOptionReason(entry.reason)) {\n    badge.textContent = 'Уже задано';\n  }"
    );

    fs.writeFileSync(
      path.join(beltDir, 'h01.json'),
      JSON.stringify({ id: 'h01', ok: true, reason: '', project: beltCandidate, signals: { living: 100 }, hash: 'b1', baseBeltArea: 12.5, keptBeltArea: 12.1, woodArea: 4.2 })
    );
    fs.writeFileSync(
      path.join(beltDir, 'h21.json'),
      JSON.stringify({ id: 'h21', ok: false, reason: 'нет места', project: null, signals: {}, hash: '', baseBeltArea: 10.0, keptBeltArea: 0, woodArea: 0 })
    );

    const r1 = addBeltCard({ webDir, beltDir });
    assert.equal(r1.applicableCount, 2);
    assert.equal(r1.beltOk, 1);
    assert.equal(r1.beltFail, 1);

    // Re-run -> idempotent (no duplicate card or duplicate notes)
    const r2 = addBeltCard({ webDir, beltDir });
    assert.equal(r2.beltOk, 1);

    const out = JSON.parse(fs.readFileSync(path.join(webDir, 'data.json'), 'utf8'));
    const beltActions = out.actions.filter((a) => a.id === 'belt');
    assert.equal(beltActions.length, 1);
    assert.equal(beltActions[0].coverage, 1);
    assert.equal(beltActions[0].refusedCount, 1);
    assert.equal(beltActions[0].label, 'Дерево с сохранением пояса');

    const h01 = out.houses[0].entries;
    assert.equal(h01.belt.ok, true);
    assert.ok(h01.belt.patch);
    assert.match(h01.belt.note, /12\.5/);
    assert.match(h01.belt.note, /12\.1/);
    assert.match(h01.belt.note, /4\.2/);
    assert.equal(h01.wood.note.split('Исчезла прежняя отделка первого этажа. См. вариант с сохранением пояса.').length - 1, 1);
    assert.match(h01.bundle.note, /Исчезла прежняя отделка первого этажа\. См\. вариант с сохранением пояса\./);
    assert.match(h01.bundle.note, /Нужна проверка водоотвода до выдачи проекта\./);

    const h21 = out.houses[1].entries;
    assert.equal(h21.belt.ok, false);
    assert.equal(h21.belt.patch, undefined);
    assert.match(h21.belt.note, /нет места/);
    // belt must NOT carry critic weak-contrast note
    assert.doesNotMatch(h21.belt.note, /критик/);
    assert.match(h21.wood.note, /По оценке критика акцент с улицы слабо заметен\./);

    const h02 = out.houses[2].entries;
    assert.equal(h02.belt.reason, 'unchanged-input');
    assert.equal(h02.belt.beltNotApplicable, true);
    assert.match(h02.belt.note, /У дома не было пояса на первом этаже\. Дополнительная проверка не нужна\./);

    const html = fs.readFileSync(path.join(webDir, 'index.html'), 'utf8');
    assert.equal(html.split('Последняя карточка проверяется только на домах с поясом на первом этаже.').length - 1, 1);

    const app = fs.readFileSync(path.join(webDir, 'app.mjs'), 'utf8');
    assert.equal(app.split('entry.beltNotApplicable').length - 1, 1);
    assert.match(app, /Без пояса/);
    assert.match(app, /Исходник/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

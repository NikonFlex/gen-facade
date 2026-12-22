import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { prepare as prepareGallery } from '../tools/hybrid/gf822/gallery.mjs';
import { buildIssues, buildReport } from '../tools/hybrid/gf822/report.mjs';

const PNG_1X1 =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ioAAAAASUVORK5CYII=';

function makeRow(overrides = {}) {
  return {
    ok: true,
    reason: '',
    s: 100,
    a: 90,
    loss: 0.5,
    width: 100,
    shutters: 100,
    finish: 100,
    label: 'Вариант',
    edits: 2,
    option: { cm: 10, group: false, theme: 3, code: 45, scale: 1, fold: false },
    ...overrides,
  };
}

function makeFixture(count = 48) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gf822rep-'));
  fs.mkdirSync(path.join(root, 'rows'), { recursive: true });
  fs.mkdirSync(path.join(root, 'eyes'), { recursive: true });
  const visionRows = [];

  for (let i = 1; i <= count; i++) {
    const id = `601-h${String(i).padStart(2, '0')}`;
    const isPartial = i === 1;
    const isFirstFail = i === 2;
    const isSoloWorse = i === 3;

    const baseRow = makeRow({ s: 0, a: 80, loss: 0, width: 0, shutters: 0, finish: 0, label: 'Исходный', edits: 0 });
    const firstRow = isFirstFail
      ? { ok: false, reason: 'light', option: { cm: 10, group: false, theme: 3, code: 45, scale: 1, fold: false } }
      : makeRow({ s: 50, a: 82, loss: 1.2, width: 100, shutters: 0, finish: 50, label: 'Первая проба', edits: 1 });
    const soloRow = isSoloWorse
      ? makeRow({ s: 0, a: 70, loss: 2.0, width: 0, shutters: 0, finish: 0, label: 'Независимая хуже', edits: 2 })
      : makeRow({ s: 75, a: 85, loss: 1.0, width: 100, shutters: 50, finish: 75, label: 'Независимая', edits: 2 });
    const bestRow = isPartial
      ? makeRow({
          s: 75,
          a: 85,
          loss: 1.5,
          width: 100,
          shutters: 50,
          finish: 75,
          finishIssue: 'контраст ниже порога',
          label: 'Лучший частичный',
          edits: 2,
          option: { cm: 10, group: false, theme: 3, code: 45, scale: 1, fold: false },
        })
      : makeRow({ s: 100, a: 95, loss: 0.8, width: 100, shutters: 100, finish: 100, label: 'Полный', edits: 3 });
    const extraFailA = { ok: false, reason: 'light', option: { cm: 10, group: true, theme: 3, code: 45, scale: 1, fold: false } };
    const extraFailB = { ok: false, reason: 'pier', option: { cm: 10, group: false, theme: 3, code: 47, scale: 1, fold: false } };

    const rows = [baseRow, firstRow, soloRow, bestRow, extraFailA, extraFailB];
    const picks = {
      base: 0,
      first: isFirstFail ? 0 : 1,
      solo: isSoloWorse ? 0 : 2,
      best: isPartial ? 2 : 3,
    };
    const attempts = { first: 1, solo: 2 };

    fs.writeFileSync(
      path.join(root, 'rows', `${id}.json`),
      JSON.stringify({ id, key: id, rows, picks, attempts, project: { version: '2.5' } })
    );

    const samples = i <= 5 ? [{ opening: 0, job: 'shutters', kind: 'standard', yes: true }] : [];
    fs.writeFileSync(
      path.join(root, 'eyes', `${id}.json`),
      JSON.stringify({ id, images: { source: PNG_1X1, first: PNG_1X1, actual: PNG_1X1 }, samples })
    );
    for (const s of samples) {
      visionRows.push({
        id,
        opening: s.opening,
        kind: s.kind,
        isolated: ['shutters', 'same'],
        direct: ['shutters', 'same'],
      });
    }
  }

  fs.writeFileSync(path.join(root, 'vision.json'), JSON.stringify({ rows: visionRows }));
  return root;
}

test('buildReport generates valid results.json and gallery.json compatible with gallery.mjs', () => {
  const root = makeFixture(48);
  try {
    const { results, gallery } = buildReport({ root });

    assert.equal(results.count, 48);
    assert.equal(results.methods.best.full, 47);
    assert.equal(results.methods.base.full, 0);
    assert.equal(results.rollbacks.first, 1);
    assert.equal(results.rollbacks.solo, 1);
    assert.equal(results.refusals.byReason.light, 49);
    assert.equal(results.refusals.byReason.pier, 48);
    assert.equal(results.comparisons.bestVsFirst.better, 48);
    assert.equal(results.comparisons.bestVsSolo.better, 47);
    assert.equal(results.comparisons.bestVsSolo.equal, 1);

    assert.equal(gallery.cases.length, 48);
    assert.ok(gallery.cases[0].issues.length >= 1, 'partial house should report frequent refusal reasons');
    assert.ok(gallery.cases[1].issues.some((t) => /перв/i.test(t)), 'first failure should be explained in Russian');
    assert.ok(gallery.cases[2].issues.some((t) => /откат|независим/i.test(t)), 'solo rollback should be explained');

    // Verify full compatibility with gallery.mjs
    const prepared = prepareGallery(gallery);
    assert.equal(prepared.checks.total, 5);
    assert.equal(prepared.summary.best.full, 47);

    // Files written atomically
    assert.ok(fs.existsSync(path.join(root, 'results.json')));
    assert.ok(fs.existsSync(path.join(root, 'gallery.json')));
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test('buildReport rejects incomplete house count, wrong best pick, missing rollback, bad range, and vision mismatch', () => {
  const small = makeFixture(3);
  try {
    assert.throws(() => buildReport({ root: small }), /48/);
  } finally {
    fs.rmSync(small, { recursive: true, force: true });
  }

  const badBest = makeFixture(48);
  try {
    const p = path.join(badBest, 'rows', '601-h01.json');
    const doc = JSON.parse(fs.readFileSync(p, 'utf8'));
    doc.picks.best = 0;
    fs.writeFileSync(p, JSON.stringify(doc));
    assert.throws(() => buildReport({ root: badBest }), /best|rank/i);
  } finally {
    fs.rmSync(badBest, { recursive: true, force: true });
  }

  const badRollback = makeFixture(48);
  try {
    const p = path.join(badRollback, 'rows', '601-h03.json');
    const doc = JSON.parse(fs.readFileSync(p, 'utf8'));
    doc.picks.solo = 2; // worse than base, must roll back to 0
    fs.writeFileSync(p, JSON.stringify(doc));
    assert.throws(() => buildReport({ root: badRollback }), /откат|rollback|solo/i);
  } finally {
    fs.rmSync(badRollback, { recursive: true, force: true });
  }

  const badMetric = makeFixture(48);
  try {
    const p = path.join(badMetric, 'rows', '601-h01.json');
    const doc = JSON.parse(fs.readFileSync(p, 'utf8'));
    doc.rows[3].s = 105;
    fs.writeFileSync(p, JSON.stringify(doc));
    assert.throws(() => buildReport({ root: badMetric }), /0\.\.100|оценк|range/i);
  } finally {
    fs.rmSync(badMetric, { recursive: true, force: true });
  }

  const badVision = makeFixture(48);
  try {
    const vp = path.join(badVision, 'vision.json');
    const vdoc = JSON.parse(fs.readFileSync(vp, 'utf8'));
    vdoc.rows[0].opening = 99;
    fs.writeFileSync(vp, JSON.stringify(vdoc));
    assert.throws(() => buildReport({ root: badVision }), /opening|vision|samples/i);
  } finally {
    fs.rmSync(badVision, { recursive: true, force: true });
  }
});

test('buildIssues explains each incomplete goal separately with best.option fixed, finishIssue, trade-offs, and no colons/semicolons', () => {
  const baseOpt = { cm: 0, group: false, theme: null, code: 0, scale: 1, fold: false };
  const bestOpt = { cm: 0, group: false, theme: 3, code: 0, scale: 1, fold: false };
  const rows = [
    makeRow({ s: 0, a: 80, width: 0, shutters: 0, finish: 0, edits: 0, option: baseOpt }),
    // best: width=0, shutters=0, finish=70 (with finishIssue)
    makeRow({
      s: 23.3,
      a: 90,
      width: 0,
      shutters: 0,
      finish: 70,
      finishIssue: 'Низкий контраст рам и штукатурки',
      edits: 1,
      option: bestOpt,
    }),
    // width=10cm with same theme/code/scale/fold -> refused by pier
    { ok: false, reason: 'pier', option: { ...bestOpt, cm: 10, group: false } },
    { ok: false, reason: 'pier', option: { ...bestOpt, cm: 10, group: true } },
    // unrelated 5cm refusal (must NOT dominate width explanation)
    { ok: false, reason: 'grid5', option: { ...bestOpt, cm: 5, group: false } },
    // shutters code>0 with same cm/group/theme -> ok but lower overall rank (trade-off)
    makeRow({
      s: 20,
      a: 85,
      width: 0,
      shutters: 100,
      finish: 0,
      edits: 3,
      option: { ...bestOpt, code: 45, scale: 1, fold: false },
    }),
    // finish theme=4 with same cm/group/code/scale/fold -> ok with finish<100
    makeRow({
      s: 20,
      a: 88,
      width: 0,
      shutters: 0,
      finish: 60,
      finishIssue: 'Слишком тёмный тон штукатурки. Низкий контраст рам и штукатурки',
      edits: 1,
      option: { ...bestOpt, theme: 4 },
    }),
  ];

  const issues = buildIssues(rows, { base: 0, first: 1, solo: 1, best: 1 }, { first: 1, solo: 1 });
  assert.ok(issues.some((t) => /ширин|расшир/i.test(t) && /простен/i.test(t)), `width reason missing: ${issues}`);
  assert.ok(!issues.some((t) => /grid5/i.test(t)), `unrelated 5cm reason leaked: ${issues}`);
  assert.ok(issues.some((t) => /ставн/i.test(t) && /уступил/i.test(t)), `shutters trade-off missing: ${issues}`);
  assert.ok(
    issues.some((t) => /отделк|штукатур/i.test(t) && /Низкий контраст рам и штукатурки/i.test(t)),
    `finishIssue missing: ${issues}`
  );
  assert.equal(issues.join(" ").split("Низкий контраст рам и штукатурки").length, 2);
  for (const line of issues) {
    assert.ok(!line.includes(':') && !line.includes(';'), `colon/semicolon in issue: ${line}`);
  }
});

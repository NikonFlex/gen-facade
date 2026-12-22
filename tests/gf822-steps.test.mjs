import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {isDeepStrictEqual as same} from 'node:util';
import {menu, rank} from '../tools/hybrid/gf822/menu.mjs';
import {analyze, greedy, runSteps} from '../tools/hybrid/gf822/steps.mjs';

function makeDoc(id, overrides = []) {
  const opts = menu();
  const rows = opts.map(option => {
    const isBase = !option.cm && !option.theme && !option.code;
    const hit = overrides.find(o => same(o.option, option));
    if (hit) return {option, ...hit.row};
    if (isBase) return {option, ok: true, reason: '', s: 20, a: 70, edits: 0};
    return {option, ok: false, reason: 'Не пройдена проверка'};
  });
  const base = rows.findIndex(r => !r.option.cm && !r.option.theme && !r.option.code);
  const best = rank(rows);
  return {id, rows, picks: {base, best}};
}

test('greedy evaluates exactly 4+6+2=12 new variants in both orders and matches best', () => {
  const doc = makeDoc('601-h01', [
    {option: {cm: 10, group: false, theme: null, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 50, a: 75, edits: 2}},
    {option: {cm: 0, group: false, theme: 3, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 45, a: 74, edits: 1}},
    {option: {cm: 10, group: false, theme: null, code: 45, scale: 1, fold: false}, row: {ok: true, reason: '', s: 80, a: 80, edits: 3}},
    {option: {cm: 0, group: false, theme: 3, code: 45, scale: 1, fold: false}, row: {ok: true, reason: '', s: 78, a: 79, edits: 2}},
    {option: {cm: 10, group: false, theme: 3, code: 45, scale: 1, fold: false}, row: {ok: true, reason: '', s: 100, a: 88, edits: 4}},
  ]);

  const fwd = greedy(doc, ['width', 'shutters', 'finish']);
  assert.equal(fwd.pick, doc.picks.best);
  assert.equal(fwd.newTrials, 12);
  assert.deepEqual(fwd.steps.map(s => s.newIndices.length), [4, 6, 2]);
  assert.equal(fwd.steps[0].rejections.length, 3);
  assert.equal(fwd.steps[0].rejections[0].fallback, doc.picks.base);
  assert.equal(fwd.steps[0].rejections[0].reason, 'Не пройдена проверка');

  const rev = greedy(doc, ['finish', 'shutters', 'width']);
  assert.equal(rev.pick, doc.picks.best);
  assert.equal(rev.newTrials, 12);
  assert.deepEqual(rev.steps.map(s => s.newIndices.length), [2, 6, 4]);
});

test('forward order loses to joint best while reverse reaches it; logs fallback reason', () => {
  const doc = makeDoc('601-h02', [
    // Forward picks cm=10 first (s=55 > cm=5 s=40), then shutters fails on cm=10.
    {option: {cm: 10, group: false, theme: null, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 55, a: 72, edits: 2}},
    {option: {cm: 5, group: false, theme: null, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 40, a: 72, edits: 2}},
    {option: {cm: 10, group: false, theme: null, code: 45, scale: 1, fold: false}, row: {ok: false, reason: 'Потеря света более 5%'}},
    {option: {cm: 10, group: false, theme: 3, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 75, a: 76, edits: 3}},
    // Reverse picks theme=3, then shutters=45, then cm=5 -> joint best s=100.
    {option: {cm: 0, group: false, theme: 3, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 45, a: 75, edits: 1}},
    {option: {cm: 0, group: false, theme: 3, code: 45, scale: 1, fold: false}, row: {ok: true, reason: '', s: 78, a: 80, edits: 2}},
    {option: {cm: 5, group: false, theme: 3, code: 45, scale: 1, fold: false}, row: {ok: true, reason: '', s: 100, a: 90, edits: 4}},
  ]);

  const report = analyze([doc]);
  assert.equal(report.forward.matchesBest, 0);
  assert.equal(report.forward.lostByS, 1);
  assert.equal(report.forward.full, 0);
  assert.equal(report.forward.meanS, 75);
  assert.equal(report.forward.meanA, 76);
  assert.equal(report.forward.losers.length, 1);
  assert.equal(report.forward.losers[0].id, '601-h02');
  assert.equal(report.forward.losers[0].deltaS, -25);

  const shutterStep = report.forward.cases[0].steps[1];
  assert.equal(shutterStep.goal, 'shutters');
  assert.equal(shutterStep.changed, false);
  const lightFail = shutterStep.rejections.find(r => r.reason === 'Потеря света более 5%');
  assert.ok(lightFail);
  assert.equal(lightFail.fallback, shutterStep.start);

  assert.equal(report.reverse.matchesBest, 1);
  assert.equal(report.reverse.lostByS, 0);
  assert.equal(report.reverse.full, 1);
  assert.deepEqual(report.reverse.losers, []);
});

test('tie-breaking uses menu.rank (s, a, edits, menu order) including current', () => {
  const doc = makeDoc('601-h03', [
    // Same s=20, same a=70, more edits -> must keep base (edits=0)
    {option: {cm: 10, group: false, theme: null, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 20, a: 70, edits: 2}},
    // Same s=20, higher a=85 -> must pick theme=4
    {option: {cm: 0, group: false, theme: 4, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 20, a: 85, edits: 1}},
  ]);
  const res = greedy(doc, ['width', 'shutters', 'finish']);
  assert.equal(res.steps[0].changed, false);
  assert.equal(res.steps[2].changed, true);
  assert.equal(res.pick, doc.picks.best);
});

test('rejects invalid docs and detects if greedy would exceed recorded best', () => {
  const doc = makeDoc('601-h04', [
    {option: {cm: 10, group: false, theme: null, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 60, a: 80, edits: 1}},
  ]);
  const corrupted = structuredClone(doc);
  corrupted.picks.best = corrupted.picks.base;
  assert.throws(() => analyze([corrupted]));

  const shortRows = structuredClone(doc);
  shortRows.rows = shortRows.rows.slice(0, 10);
  assert.throws(() => analyze([shortRows]));

  const badBase = structuredClone(doc);
  badBase.rows[badBase.picks.base].ok = false;
  assert.throws(() => analyze([badBase]));
});

test('runSteps reads synthetic rows dir and writes steps.json atomically', () => {
  const dir = mkdtempSync(join(tmpdir(), 'gf822-steps-'));
  try {
    const d1 = makeDoc('601-h01', [
      {option: {cm: 10, group: false, theme: null, code: 0, scale: 1, fold: false}, row: {ok: true, reason: '', s: 100, a: 80, edits: 1}},
    ]);
    const d2 = makeDoc('601-h02');
    writeFileSync(join(dir, '601-h01.json'), JSON.stringify(d1));
    writeFileSync(join(dir, '601-h02.json'), JSON.stringify(d2));

    const outPath = join(dir, 'steps.json');
    const report = runSteps(dir, outPath, ['601-h01', '601-h02']);
    const saved = JSON.parse(readFileSync(outPath, 'utf8'));
    assert.deepEqual(saved, report);
    assert.equal(saved.houses, 2);
    assert.equal(saved.forward.matchesBest, 2);
    assert.equal(saved.reverse.matchesBest, 2);
    assert.equal(readdirSync(dir).some(f => f.endsWith('.tmp')), false);
  } finally {
    rmSync(dir, {recursive: true, force: true});
  }
});

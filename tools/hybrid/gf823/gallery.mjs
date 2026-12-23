import assert from 'node:assert/strict';
import { readFileSync, renameSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const STATUSES = Object.freeze({
  prior: 'Уже было в GF8.22',
  gain: 'Добавлено в GF8.23',
  blocked: 'Осталось невыполненным',
});

function assertMetric(val, label) {
  assert(
    typeof val === 'number' && Number.isFinite(val) && val >= 0 && val <= 100,
    `Некорректная оценка ${label}: ${val}`
  );
}

function hasExtraEdit(c) {
  return c.extra > 0 || c.walls.some((w) => w.changes.some((ch) => ch.living === false));
}

function hasMultiWallExtra(c) {
  const changedWalls = c.walls.filter((w) => w.changes.length > 0);
  return changedWalls.length > 1 && hasExtraEdit(c);
}

export function pickWall(c) {
  const both = c.walls.find(
    (w) => w.changes.some((ch) => ch.living === true) && w.changes.some((ch) => ch.living === false)
  );
  if (both) return both.wall;
  const living = c.walls.find((w) => w.changes.some((ch) => ch.living === true));
  if (living) return living.wall;
  const any = c.walls.find((w) => w.changes.length > 0);
  return any ? any.wall : c.walls[0].wall;
}

function verify({ cases }) {
  assert(Array.isArray(cases) && cases.length > 0, 'Нет домов');
  const ids = new Set();
  for (const c of cases) {
    assert(typeof c.id === 'string' && c.id.length > 0 && !ids.has(c.id), `Неверный или повторный дом: ${c.id}`);
    ids.add(c.id);
    assert(Object.hasOwn(STATUSES, c.status), `Неизвестный статус у ${c.id}: ${c.status}`);
    for (const side of ['old', 'best']) {
      assert(c[side] && typeof c[side] === 'object', `${c.id}: нет ${side}`);
      assertMetric(c[side].s, `${c.id}.${side}.s`);
      assertMetric(c[side].a, `${c.id}.${side}.a`);
    }
    assert(typeof c.loss === 'number' && Number.isFinite(c.loss), `${c.id}: некорректная loss`);
    assert(Number.isInteger(c.extra) && c.extra >= 0, `${c.id}: некорректное extra`);
    assert(Number.isInteger(c.attempts) && c.attempts >= 0, `${c.id}: некорректное attempts`);
    assert(Array.isArray(c.issues) && c.issues.every((x) => typeof x === 'string'), `${c.id}: неверный issues`);
    assert(Array.isArray(c.walls) && c.walls.length > 0, `${c.id}: нет стен`);

    const wallNums = new Set();
    for (const w of c.walls) {
      assert(Number.isInteger(w.wall) && w.wall >= 1 && !wallNums.has(w.wall), `${c.id}: неверный номер стены ${w.wall}`);
      wallNums.add(w.wall);
      assert(typeof w.old === 'string' && w.old.length > 0, `${c.id} стена ${w.wall}: нет old PNG`);
      assert(typeof w.best === 'string' && w.best.length > 0, `${c.id} стена ${w.wall}: нет best PNG`);
      assert(Array.isArray(w.changes), `${c.id} стена ${w.wall}: нет changes`);
      for (const ch of w.changes) {
        assert(Number.isInteger(ch.opening) && ch.opening >= 1, `${c.id} стена ${w.wall}: неверный номер окна ${ch.opening}`);
        assert(typeof ch.living === 'boolean', `${c.id} стена ${w.wall}: неверный living`);
        assert(typeof ch.from === 'number' && Number.isFinite(ch.from) && ch.from > 0, `${c.id}: неверное from`);
        assert(typeof ch.to === 'number' && Number.isFinite(ch.to) && ch.to > 0, `${c.id}: неверное to`);
      }
    }
  }
}

export function prepare(data) {
  verify(data);
  const { cases } = data;
  const all = cases.map((_, i) => i);
  const gain = all.filter((i) => cases[i].status === 'gain');
  const prior = all.filter((i) => cases[i].status === 'prior');
  const blocked = all.filter((i) => cases[i].status === 'blocked');
  const extra = all.filter((i) => hasExtraEdit(cases[i]));

  const initial =
    gain.find((i) => hasMultiWallExtra(cases[i])) ??
    gain.find((i) => hasExtraEdit(cases[i])) ??
    gain[0] ??
    0;

  const mean = (fn) => cases.reduce((acc, c) => acc + fn(c), 0) / cases.length;
  const summary = {
    total: cases.length,
    prior: prior.length,
    gain: gain.length,
    blocked: blocked.length,
    oldFull: cases.filter((c) => c.old.s === 100).length,
    bestFull: cases.filter((c) => c.best.s === 100).length,
    oldS: mean((c) => c.old.s),
    oldA: mean((c) => c.old.a),
    bestS: mean((c) => c.best.s),
    bestA: mean((c) => c.best.a),
    maxLoss: Math.max(...cases.map((c) => c.loss)),
  };

  return {
    initial,
    summary,
    statuses: STATUSES,
    filters: { all, gain, extra, prior, blocked },
  };
}

export function build(data) {
  const payload = { cases: data.cases, ...prepare(data) };
  const page = readFileSync(new URL('./page.html', import.meta.url), 'utf8');
  return page.replace('/*PAYLOAD*/', () => JSON.stringify(payload).replaceAll('<', '\\u003c'));
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const root = 'outputs/gf823/';
  const tmp = `${root}index.${process.pid}.tmp`;
  const data = JSON.parse(readFileSync(`${root}gallery.json`, 'utf8'));
  writeFileSync(tmp, build(data), 'utf8');
  renameSync(tmp, `${root}index.html`);
}

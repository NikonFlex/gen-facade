import {expandSites, measure, panel, read, root as gf829Root, save} from '../gf829/data.mjs';
import assert from 'node:assert/strict';
import {existsSync, mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

const {halfMenu} = await import('../gf827/half.mjs');
const {generate} = await import('../fresh/synth/core.mjs');
const {lib} = await import('../gf88/scan.mjs');

const EPS = 1e-6;
const defaultBuild = p => generate(lib, structuredClone(p.input));

export function addSitesHalf(h, rows, expandSitesFn = expandSites) {
  const additions = [];
  for (const r of rows) {
    assert.equal(r.cm, 5, 'Expected cm=5 half-step row');
    const expanded = expandSitesFn(h, [r]);
    if (expanded.length === 2) {
      additions.push({...expanded[1], cm: r.cm, shifts: [...r.shifts]});
    }
  }
  return rows.concat(additions);
}

export function pickBest(rows) {
  let best = -1;
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i];
    if (!r || r.ok !== true) continue;
    if (best === -1) {
      best = i;
      continue;
    }
    const b = rows[best];
    if (r.extra < b.extra || (r.extra === b.extra && r.a > b.a + EPS)) {
      best = i;
    }
  }
  return best;
}

export function reserve(item, {
  buildFn = defaultBuild,
  halfMenuFn = halfMenu,
  expandSitesFn = expandSites,
  measureFn = measure,
} = {}) {
  const h = buildFn(item.project);
  const {blocked, rows: halfRows} = halfMenuFn(item, h);
  const rows = addSitesHalf(h, halfRows, expandSitesFn);
  const measured = measureFn(item, {id: item.id, key: item.key, blocked, rows});
  const best = pickBest(measured.rows);
  return {
    id: item.id,
    key: item.key,
    base: measured.base,
    blocked,
    rows: measured.rows,
    best,
  };
}

export function runReserve({
  items,
  part = 0,
  total = 1,
  testDir = `${gf829Root}test`,
  outDir = 'outputs/gf830/reserve',
  reserveFn = reserve,
} = {}) {
  assert(Number.isInteger(total) && total >= 1 && Number.isInteger(part) && part >= 0 && part < total, 'Invalid part/total');
  const unsolved = [];
  for (const item of items) {
    const doc = read(join(testDir, `${item.id}.json`));
    assert.equal(doc.id, item.id, `id mismatch for ${item.id}`);
    assert.equal(doc.key, item.key, `key mismatch for ${item.id}`);
    if (!doc.rows.some(r => r.ok === true)) unsolved.push(item);
  }
  mkdirSync(outDir, {recursive: true});
  const written = [];
  for (let i = 0; i < unsolved.length; i++) {
    if (i % total !== part) continue;
    const item = unsolved[i];
    const dest = join(outDir, `${item.id}.json`);
    assert(!existsSync(dest), `Refusing to overwrite ${dest}`);
    const doc = reserveFn(item);
    save(dest, doc);
    written.push(doc);
  }
  return written;
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const part = Number(process.argv[2] ?? 0);
  const total = Number(process.argv[3] ?? 1);
  const written = runReserve({items: panel(), part, total});
  for (const doc of written) {
    console.log(doc.id, doc.rows.length, doc.best);
  }
}

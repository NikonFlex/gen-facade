import assert from 'node:assert/strict';
import {existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync, mkdirSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test from 'node:test';
import {openHouse} from '../tools/hybrid/gf9/data.mjs';
import {livingWalls, trial} from '../tools/hybrid/gf91/groups.mjs';
import {checkPick, finish, renderHouse, walls} from '../tools/hybrid/gf91/render.mjs';

function loadTrainItem(index = 0) {
 const items = JSON.parse(readFileSync('outputs/gf9/train.json', 'utf8'));
 return items[index];
}

function toPick(r, raw) {
 return {
  hash: r.hash,
  a: r.a,
  lux: r.lux,
  flags: r.flags,
  windows: r.windows,
  outside: r.outside.length,
  raw,
  extra: 'keep-me',
 };
}

test('walls picks entry wall like gf9 and living wall as first of livingWalls(state)', () => {
 const state = openHouse(loadTrainItem(0));
 const expectedLiving = livingWalls(state)[0];
 const expectedEntry = state.ctx.project.input.fixed.findIndex(xs => xs.some(o => o.kind === 'entry'));
 assert.deepEqual(walls(state), {entry: expectedEntry, living: expectedLiving});
});

test('checkPick validates base and groups trial results', () => {
 const state = openHouse(loadTrainItem(0));
 const basePick = toPick(state.base, null);
 checkPick(state, basePick);

 const raw = {dw: 0, up: 0, scope: 0, theme: 7, material: 'brick'};
 const res = trial(state, raw);
 assert.equal(res.ok, true);
 checkPick(state, toPick(res, raw));

 assert.throws(() => checkPick(state, {...basePick, hash: 'wrong-hash'}));
 assert.throws(() => checkPick(state, {...basePick, outside: 1}));
});

test('renderHouse deduplicates by hash, renders SVGs to target dir, and preserves pick fields', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf91-render-'));
 try {
  const webDir = join(tmp, 'gallery/');
  mkdirSync(join(webDir, 'houses'), {recursive: true});
  const item = loadTrainItem(0);
  const state = openHouse(item);
  const basePick = toPick(state.base, null);
  const raw = {dw: 0, up: 0, scope: 0, theme: 7, material: 'brick'};
  const altRes = trial(state, raw);
  assert.equal(altRes.ok, true);
  const altPick = toPick(altRes, raw);

  const jobs = [
   {
    id: `${item.id}/1`,
    methods: {
     base: basePick,
     old: basePick,
     fixed: basePick,
     global: altPick,
     top: altPick,
     net: altPick,
    },
   },
  ];
  const panel = renderHouse(item, jobs, true, {webDir});
  assert.equal(panel.id, item.id);
  assert.equal(panel.replay, true);
  assert.equal(panel.count, 2);
  const m = panel.jobs[0].methods;
  assert.equal(m.base.extra, 'keep-me');
  assert.deepEqual(m.base.views, m.old.views);
  assert.deepEqual(m.global.views, m.net.views);
  for (const name of ['sheet', 'entry', 'living']) {
   const rel = m.base.views[name];
   assert.ok(existsSync(join(webDir, rel)));
   assert.ok(readFileSync(join(webDir, rel), 'utf8').includes('<svg'));
  }
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

test('finish validates dynamic lengths, copies gf9.css when referenced, and writes gallery.json', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf91-finish-'));
 try {
  const rootDir = join(tmp, 'gf91/');
  const webDir = join(rootDir, 'gallery/');
  const assetsDir = join(tmp, 'assets/');
  const gf9Css = join(tmp, 'gf9-style.css');
  mkdirSync(join(webDir, 'houses'), {recursive: true});
  mkdirSync(join(rootDir, 'panels'), {recursive: true});
  mkdirSync(assetsDir, {recursive: true});

  writeFileSync(join(assetsDir, 'index.html'), '<link rel="stylesheet" href="gf9.css">');
  writeFileSync(join(assetsDir, 'view.js'), 'export const ok = true;');
  writeFileSync(join(assetsDir, 'style.css'), 'body {}');
  writeFileSync(gf9Css, '.gf9 {}');

  const item = loadTrainItem(0);
  const svgRel = 'houses/h1-0-sheet.svg';
  writeFileSync(join(webDir, svgRel), '<svg></svg>');
  const pick = {hash: 'h1', views: {sheet: svgRel, entry: svgRel, living: svgRel}, svg: svgRel};
  const methods = {base: pick, old: pick, fixed: pick, global: pick, top: pick, net: pick};
  const panel = {
   id: item.id,
   count: 1,
   replay: true,
   jobs: [{id: `${item.id}/1`, methods}],
  };

  writeFileSync(join(rootDir, 'test.json'), JSON.stringify([item]));
  writeFileSync(join(rootDir, 'results.json'), JSON.stringify({summary: [{key: 'net', full: 1}]}));
  writeFileSync(join(rootDir, 'panels', `${item.id}.json`), JSON.stringify(panel));

  const stats = finish({rootDir, webDir, assetsDir, gf9CssPath: gf9Css});
  assert.deepEqual(stats, {houses: 1, jobs: 1, drawn: 1, replayed: 1});
  assert.equal(readFileSync(join(webDir, 'gf9.css'), 'utf8'), '.gf9 {}');
  assert.equal(readFileSync(join(webDir, 'index.html'), 'utf8'), '<link rel="stylesheet" href="gf9.css">');
  const gallery = JSON.parse(readFileSync(join(webDir, 'gallery.json'), 'utf8'));
  assert.equal(gallery.jobs.length, 1);
  assert.equal(gallery.summary.length, 1);
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

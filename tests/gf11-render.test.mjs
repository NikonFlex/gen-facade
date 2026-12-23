import assert from 'node:assert/strict';
import {existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test from 'node:test';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {measure} from '../tools/hybrid/gf11/measure.mjs';
import {finish, renderHouse, sourceDir} from '../tools/hybrid/gf11/render.mjs';

function loadValidTrainHouse() {
 const panel = JSON.parse(readFileSync('outputs/gf10/panel.json', 'utf8'));
 for (const item of panel.train.slice(0, 10)) {
  const project = JSON.parse(readFileSync(join(item.dir, 'project.json'), 'utf8'));
  const plan = JSON.parse(readFileSync(join(item.dir, 'plan.json'), 'utf8'));
  const fixed = structuredClone(project.input.fixed);
  const doors = fixed.map(row => row.filter(o => o.kind !== 'window'));
  const input = {...structuredClone(project.input), fixed: null};
  const scene = {input, doors, plan};
  const result = measure(lib, scene, fixed);
  if (result.ok) return {id: item.id, scene, fixed, result};
 }
 throw new Error('No valid train house found');
}

test('renderHouse checks hash, renders wall+sheet SVGs, replays measure and deduplicates', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf11-render-'));
 try {
  const webDir = join(tmp, 'gallery/');
  mkdirSync(join(webDir, 'houses'), {recursive: true});
  const sample = loadValidTrainHouse();
  const doc = {
   id: sample.id,
   scene: sample.scene,
   options: [{fixed: sample.fixed, tag: 'base', result: sample.result}],
  };
  const card = {
   index: 0,
   wall: 0,
   ok: true,
   reason: '',
   action: 'Исходный дом',
   windows: sample.result.windows,
   living: 100,
   other: 100,
   rays: 0,
  };
  const houseEntry = {
   id: sample.id,
   split: 'train',
   count: 1,
   valid: 1,
   kind: 'pair',
   left: card,
   right: {...card, ok: false, reason: 'demo'},
  };

  const panel = renderHouse(houseEntry, doc, true, {webDir});
  assert.equal(panel.id, sample.id);
  assert.equal(panel.replay, true);
  assert.equal(panel.cards, 2);
  assert.equal(panel.drawn, 2);
  assert.equal(panel.house.left.views.sheet, panel.house.right.views.sheet);
  assert.equal(panel.house.left.views.wall, panel.house.right.views.wall);
  for (const key of ['wall', 'sheet']) {
   const rel = panel.house.left.views[key];
   assert.ok(rel.startsWith('houses/'));
   assert.ok(existsSync(join(webDir, rel)));
   assert.ok(readFileSync(join(webDir, rel), 'utf8').includes('<svg'));
  }

  // Bad hash must throw.
  const badDoc = {...doc, options: [{...doc.options[0], result: {...sample.result, hash: '0'.repeat(64)}}]};
  assert.throws(() => renderHouse(houseEntry, badDoc, false, {webDir}));
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

test('finish validates SVGs, writes gallery-data.js, copies assets and returns stats', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf11-finish-'));
 try {
  const rootDir = join(tmp, 'gf11/');
  const webDir = join(rootDir, 'gallery/');
  const assetsDir = join(tmp, 'assets/');
  mkdirSync(join(webDir, 'houses'), {recursive: true});
  mkdirSync(join(rootDir, 'panels'), {recursive: true});
  mkdirSync(assetsDir, {recursive: true});
  for (const name of ['index.html', 'style.css', 'view.js']) {
   writeFileSync(join(assetsDir, name), `/* ${name} */`);
  }
  const sheetRel = 'houses/h1-0-sheet.svg';
  const wallRel = 'houses/h1-0-w0.svg';
  writeFileSync(join(webDir, sheetRel), '<svg></svg>');
  writeFileSync(join(webDir, wallRel), '<svg></svg>');
  const selCard = {
   index: 0, wall: 0, ok: true, reason: '', action: 'A', windows: 4, living: 100, other: 100, rays: 0,
  };
  const card = {...selCard, views: {wall: wallRel, sheet: sheetRel}};
  const hSel = {id: 'h1', split: 'train', count: 1, valid: 1, kind: 'single', left: selCard, right: null};
  const h = {...hSel, left: card};
  writeFileSync(join(rootDir, 'selected.json'), JSON.stringify({brief: {n: 1}, houses: [hSel]}));
  writeFileSync(join(rootDir, 'panels', 'h1.json'), JSON.stringify({
   id: 'h1', replay: true, cards: 1, drawn: 2, house: h,
  }));

  const stats = finish({rootDir, webDir, assetsDir});
  assert.deepEqual(stats, {houses: 1, cards: 1, drawn: 2, replayed: 1});
  const js = readFileSync(join(webDir, 'gallery-data.js'), 'utf8');
  assert.ok(js.startsWith('globalThis.GF11_DATA = '));
  assert.ok(js.trimEnd().endsWith(';'));
  const parsed = JSON.parse(js.slice('globalThis.GF11_DATA = '.length).trimEnd().slice(0, -1));
  assert.deepEqual(parsed.brief, {n: 1});
  assert.equal(parsed.houses.length, 1);
  assert.equal(parsed.houses[0].left.views.sheet, sheetRel);
  for (const name of ['index.html', 'style.css', 'view.js']) {
   assert.equal(readFileSync(join(webDir, name), 'utf8'), `/* ${name} */`);
  }

  // Stale panel (card changed in selected.json) must fail.
  const staleSel = {...h, left: {...h.left, action: 'CHANGED'}};
  delete staleSel.left.views;
  writeFileSync(join(rootDir, 'selected.json'), JSON.stringify({brief: {n: 1}, houses: [staleSel]}));
  assert.throws(() => finish({rootDir, webDir, assetsDir}), /устарел|не совпадает/i);
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

test('sourceDir maps series=level to level_<split> and keeps other series as <split>', () => {
 assert.equal(sourceDir({split: 'main'}), 'main');
 assert.equal(sourceDir({split: 'repeat', series: 'base'}), 'repeat');
 assert.equal(sourceDir({split: 'main', series: 'level'}), 'level_main');
 assert.equal(sourceDir({split: 'repeat', series: 'level'}), 'level_repeat');
});

test('renderHouse and finish handle optional entry.compare cards with views, cache, and stale check', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf11-compare-'));
 try {
  const rootDir = join(tmp, 'gf11/');
  const webDir = join(rootDir, 'gallery/');
  const assetsDir = join(tmp, 'assets/');
  mkdirSync(join(webDir, 'houses'), {recursive: true});
  mkdirSync(join(rootDir, 'panels'), {recursive: true});
  mkdirSync(assetsDir, {recursive: true});
  for (const name of ['index.html', 'style.css', 'view.js']) {
   writeFileSync(join(assetsDir, name), `/* ${name} */`);
  }
  const sample = loadValidTrainHouse();
  const doc = {id: sample.id, scene: sample.scene, options: [{fixed: sample.fixed, tag: 'base', result: sample.result}]};
  const card = {
   index: 0, wall: 0, ok: true, reason: '', action: 'A', windows: sample.result.windows, living: 100, other: 100, rays: 0,
  };
  const entry = {
   id: sample.id,
   split: 'main',
   series: 'level',
   count: 1,
   valid: 1,
   kind: 'pair',
   left: card,
   right: card,
   compare: {left: card, right: {...card, action: 'B'}, note: 'Сравнение'},
  };
  const panel = renderHouse(entry, doc, true, {webDir});
  assert.equal(panel.cards, 4);
  assert.equal(panel.drawn, 2);
  assert.equal(panel.house.compare.note, 'Сравнение');
  assert.deepEqual(panel.house.compare.left.views, panel.house.left.views);
  assert.deepEqual(panel.house.compare.right.views, panel.house.left.views);

  writeFileSync(join(rootDir, 'selected.json'), JSON.stringify({brief: {n: 1}, houses: [entry]}));
  writeFileSync(join(rootDir, 'panels', `${sample.id}.json`), JSON.stringify(panel));
  const stats = finish({rootDir, webDir, assetsDir});
  assert.deepEqual(stats, {houses: 1, cards: 4, drawn: 2, replayed: 1});

  const stale = {...entry, compare: {...entry.compare, note: 'CHANGED'}};
  writeFileSync(join(rootDir, 'selected.json'), JSON.stringify({brief: {n: 1}, houses: [stale]}));
  assert.throws(() => finish({rootDir, webDir, assetsDir}), /устарел|не совпадает/i);
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

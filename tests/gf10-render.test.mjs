import assert from 'node:assert/strict';
import {existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test from 'node:test';
import {openHouse, row} from '../tools/hybrid/gf9/data.mjs';
import {judge} from '../tools/hybrid/gf10/judge.mjs';
import {paint} from '../tools/hybrid/gf10/scan.mjs';
import {checkPick, finish, renderHouse} from '../tools/hybrid/gf10/render.mjs';

function loadTrainItem(index = 0) {
 return JSON.parse(readFileSync('outputs/gf9/train.json', 'utf8'))[index];
}

function makePick(index, r) {
 return {
  index,
  hash: r.hash,
  action: index === null ? 'Исходный дом' : 'Вариант',
  gain: 0,
  full: false,
  finish: r.finish?.brick ?? 0,
  windows: r.windows,
  outside: Array.isArray(r.outside) ? r.outside.length : r.outside,
 };
}

test('checkPick verifies judge outcome against doc.options[index].outcomes[material] and base', () => {
 const item = loadTrainItem(0);
 const state = openHouse(item);
 const baseWinCount = state.ctx.project.input.fixed.flat().filter(o => o.kind === 'window').length;
 const baseOut = {...row(state.base), windows: baseWinCount};
 const basePick = makePick(null, baseOut);
 const doc = {
  options: [
   {
    fixed: structuredClone(state.ctx.project.input.fixed),
    outcomes: {},
   },
  ],
 };
 const painted = paint(state.ctx.project, doc.options[0].fixed, 'brick');
 const judged = row(judge(state, painted));
 assert.equal(judged.ok, true);
 doc.options[0].outcomes.brick = judged;

 checkPick(state, doc, {material: 'brick'}, basePick);
 checkPick(state, doc, {material: 'brick'}, makePick(0, judged));
 assert.throws(() => checkPick(state, doc, {material: 'brick'}, {...makePick(0, judged), hash: 'bad'}));
 assert.throws(() => checkPick(state, doc, {material: 'brick'}, {...makePick(0, judged), outside: 99}));
});

test('renderHouse deduplicates by hash, uses original walls, renders 3 SVGs and preserves pick fields', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf10-render-'));
 try {
  const webDir = join(tmp, 'gallery/');
  mkdirSync(join(webDir, 'houses'), {recursive: true});
  const item = loadTrainItem(0);
  const state = openHouse(item);
  const baseWinCount = state.ctx.project.input.fixed.flat().filter(o => o.kind === 'window').length;
  const basePick = makePick(null, {...row(state.base), windows: baseWinCount});
  const optFixed = structuredClone(state.ctx.project.input.fixed);
  const painted = paint(state.ctx.project, optFixed, 'brick');
  const judged = row(judge(state, painted));
  assert.equal(judged.ok, true);
  const optPick = makePick(0, judged);
  const doc = {options: [{fixed: optFixed, outcomes: {brick: judged}}]};
  const jobs = [
   {
    id: `${item.id}/1`,
    request: 'req',
    material: 'brick',
    goal: 5,
    methods: {base: basePick, edit: optPick, axes: optPick, design: optPick},
   },
  ];
  const panel = renderHouse(item, doc, jobs, true, {webDir});
  assert.equal(panel.id, item.id);
  assert.equal(panel.replay, true);
  assert.equal(panel.count, 2);
  const m = panel.jobs[0].methods;
  assert.deepEqual(m.edit.views, m.design.views);
  assert.deepEqual(m.axes.views, m.design.views);
  for (const name of ['entry', 'living', 'sheet']) {
   assert.ok(m.base.views[name].startsWith('houses/'));
   assert.ok(existsSync(join(webDir, m.base.views[name])));
   assert.ok(readFileSync(join(webDir, m.base.views[name]), 'utf8').includes('<svg'));
  }
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

test('finish preserves selected job order, validates SVGs, copies assets and writes gallery.json', () => {
 const tmp = mkdtempSync(join(tmpdir(), 'gf10-finish-'));
 try {
  const rootDir = join(tmp, 'gf10/');
  const webDir = join(rootDir, 'gallery/');
  const assetsDir = join(tmp, 'assets/');
  mkdirSync(join(webDir, 'houses'), {recursive: true});
  mkdirSync(join(rootDir, 'panels'), {recursive: true});
  mkdirSync(assetsDir, {recursive: true});

  for (const name of ['index.html', 'style.css', 'view.js']) {
   writeFileSync(join(assetsDir, name), `/* ${name} */`);
  }
  const svgRel = 'houses/h1-0-sheet.svg';
  writeFileSync(join(webDir, svgRel), '<svg></svg>');
  const pick = {index: null, hash: 'h1', views: {entry: svgRel, living: svgRel, sheet: svgRel}};
  const j1 = {id: 'h1/1', methods: {base: pick, edit: pick, axes: pick, design: pick}};
  const j2 = {id: 'h2/1', methods: {base: pick, edit: pick, axes: pick, design: pick}};
  const jMissing = {id: 'h3/1', methods: {base: pick, edit: pick, design: pick}};

  writeFileSync(join(rootDir, 'panel.json'), JSON.stringify({main: [{id: 'h1'}], repeat: [{id: 'h2'}]}));
  writeFileSync(join(rootDir, 'selected.json'), JSON.stringify({summary: [{key: 'design'}], jobs: [j2, j1]}));
  writeFileSync(join(rootDir, 'panels', 'h1.json'), JSON.stringify({id: 'h1', count: 1, replay: true, jobs: [j1]}));
  writeFileSync(join(rootDir, 'panels', 'h2.json'), JSON.stringify({id: 'h2', count: 2, replay: false, jobs: [j2]}));

  const stats = finish({rootDir, webDir, assetsDir});
  assert.deepEqual(stats, {houses: 2, jobs: 2, drawn: 3, replayed: 1});
  const gallery = JSON.parse(readFileSync(join(webDir, 'gallery.json'), 'utf8'));
  assert.deepEqual(gallery.jobs.map(j => j.id), ['h2/1', 'h1/1']);
  for (const name of ['index.html', 'style.css', 'view.js']) {
   assert.equal(readFileSync(join(webDir, name), 'utf8'), `/* ${name} */`);
  }

  writeFileSync(join(rootDir, 'panel.json'), JSON.stringify({main: [{id: 'h3'}], repeat: []}));
  writeFileSync(join(rootDir, 'selected.json'), JSON.stringify({summary: [{key: 'design'}], jobs: [jMissing]}));
  writeFileSync(join(rootDir, 'panels', 'h3.json'), JSON.stringify({id: 'h3', count: 1, replay: false, jobs: [jMissing]}));
  assert.throws(() => finish({rootDir, webDir, assetsDir}), /Нет метода axes/);
 } finally {
  rmSync(tmp, {recursive: true, force: true});
 }
});

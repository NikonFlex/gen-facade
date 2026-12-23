import assert from 'node:assert/strict';
import test from 'node:test';
import {masked} from '../tools/hybrid/gf833/data.mjs';
import {auditHouse} from '../tools/hybrid/gf833/audit.mjs';

function makeFlags(passCount = 8) {
 return Array.from({length: 12}, (_, i) => (i < 10 ? i < passCount : null));
}

function makeBaseProject() {
 return {
  yard: {garden: 'scandi'},
  input: {
   roof: 'gable',
   level: 3.0,
   rooms: [{use: 'living'}, {use: 'bedroom'}],
   fixed: [
    [
     {kind: 'window', u: 2.0, width: 1.5, b: 0.9, t: 2.3, panes: 2},
     {kind: 'window', u: 5.0, width: 1.2, b: 0.9, t: 2.3, panes: 2},
     {kind: 'entry', u: 3.5, width: 1.2, b: 0.0, t: 2.2, panes: 1},
    ],
   ],
  },
 };
}

function fakeFindRoom(_rooms, _level, _wall, o) {
 return o.u < 3 ? {use: 'living'} : {use: 'bedroom'};
}

function fakeProjectFor(project, row) {
 const next = structuredClone(project);
 for (let j = 0; j < row.changes.length; j++) {
  const [w, i] = row.changes[j];
  const o = next.input.fixed[w][i];
  o.width = Number((o.width + 0.1).toFixed(6));
  if (row.adjust) {
   o.u = Number((o.u + row.shifts[j] / 100).toFixed(6));
   o.b = Number((o.b + row.sills[j] / 100).toFixed(6));
  }
 }
 if (row.repair) next.input.gf824 = structuredClone(row.repair);
 return next;
}

function okRow(row, hash, a = 80) {
 return {
  ...structuredClone(row),
  ok: true,
  reason: '',
  a,
  hash,
  rays: 4,
  loss: 0,
  shadow: 0,
  third: 0,
  flags: makeFlags(a / 10),
 };
}

function failRow(row, reason) {
 return {...structuredClone(row), ok: false, reason};
}

function makeFixture() {
 const project = makeBaseProject();
 const item = {id: '691-h01', key: 'poly-691-1', project};
 const base = {a: 70, hash: 'h-base', rays: 4};

 // Old menu has 3 rows; firstPair measured indices [0, 2], leaving rows[1] === null!
 const oldMenuRows = [
  {changes: [[0, 0]], shifts: [0], cm: 10, extra: 0, repair: null, features: {extra: 0}, rule: 30},
  {changes: [[0, 0]], shifts: [0], cm: 10, extra: 0, repair: {walls: [0], spacing: true}, features: {extra: 0}, rule: 20},
  {changes: [[0, 0], [0, 1]], shifts: [0, 0], cm: 10, extra: 1, repair: null, features: {extra: 1}, rule: 10},
 ];
 const oldMenu = {id: item.id, key: item.key, total: 3, blocked: {}, geometries: 2, rows: oldMenuRows};
 const first = {
  id: item.id,
  key: item.key,
  base: structuredClone(base),
  indices: [0, 2],
  rows: [failRow(oldMenuRows[0], 'Изменился состав прежнего декора'), null, failRow(oldMenuRows[2], 'геометрия')],
 };

 // Second menu doc with loc_* features
 const docRows = [
  {
   adjust: true,
   cm: 10,
   changes: [[0, 0]],
   shifts: [-5],
   sills: [0],
   extra: 0,
   repair: null,
   features: {extra: 0, loc_gap_left: 0.4},
   rule: 25,
  },
  {
   adjust: false,
   cm: 10,
   changes: [[0, 0]],
   shifts: [0],
   sills: [0],
   extra: 0,
   repair: {walls: [0], local32: {rail: false, walls: [0], sites: [], fold: []}},
   features: {extra: 0, loc_gap_left: 0.1},
   rule: 40,
  },
 ];
 const doc = {id: item.id, key: item.key, blocked: {}, baseline: 1, rows: docRows};
 const controlMenu = {...structuredClone(doc), rows: doc.rows.map(r => masked(r, 'control'))};
 const oldMaskedMenu = {...structuredClone(doc), rows: doc.rows.map(r => masked(r, 'old'))};

 const next = {
  ...structuredClone(doc),
  base: structuredClone(base),
  rows: [okRow(docRows[0], 'h-next-0', 80), failRow(docRows[1], 'Потеря света')],
 };

 // rule: [1(40), 0(25)]
 // net: [0(0.9), 1(0.2)] -> [0, 1]
 // control: tie 0.5 -> rule desc => [1, 0]
 // old: [1(0.7), 0(0.3)] -> [1, 0]
 const scores = {
  net: [{ok: 0.9, decor: 0.05}, {ok: 0.2, decor: 0.3}],
  control: [{ok: 0.5, decor: 0.1}, {ok: 0.5, decor: 0.1}],
  old: [{ok: 0.3, decor: 0.2}, {ok: 0.7, decor: 0.1}],
 };
 const order = {
  rule: [1, 0],
  net: [0, 1],
  control: [1, 0],
  old: [1, 0],
 };
 return {item, oldMenu, first, doc, controlMenu, oldMaskedMenu, next, scores, order};
}

test('auditHouse replays firstPair + all additional probes, verifies masked menus, orders, and +10 whitelist', async () => {
 const f = makeFixture();
 let firstCalls = 0;
 let nextCalls = 0;
 const res = await auditHouse(f.item, f.first, f.doc, f.next, f.order, f.scores, {
  menu: () => structuredClone(f.oldMenu),
  enrich: (_i, d) => d,
  firstPair: () => {
   firstCalls += 1;
   return structuredClone(f.first);
  },
  makeMenu: () => structuredClone(f.doc),
  measure: () => {
   nextCalls += 1;
   return structuredClone(f.next);
  },
  projectFor: fakeProjectFor,
  findRoom: fakeFindRoom,
  controlMenu: f.controlMenu,
  oldMenu: f.oldMaskedMenu,
 });
 assert.deepEqual(res, {id: f.item.id, ok: true, replayed: 4}); // 2 first + 2 next
 assert.equal(firstCalls, 1);
 assert.equal(nextCalls, 1);
});

test('auditHouse handles empty second menu and rejects mask drift, order error, null/indices mismatch, and bad diff', async () => {
 // Empty second menu
 const fEmpty = makeFixture();
 fEmpty.doc = {id: fEmpty.item.id, key: fEmpty.item.key, blocked: {}, baseline: 0, rows: []};
 fEmpty.next = {...structuredClone(fEmpty.doc), base: structuredClone(fEmpty.first.base)};
 fEmpty.scores = {net: [], control: [], old: []};
 fEmpty.order = {rule: [], net: [], control: [], old: []};
 const rEmpty = await auditHouse(fEmpty.item, fEmpty.first, fEmpty.doc, fEmpty.next, fEmpty.order, fEmpty.scores, {
  menu: () => structuredClone(fEmpty.oldMenu),
  enrich: (_i, d) => d,
  firstPair: () => structuredClone(fEmpty.first),
  makeMenu: () => structuredClone(fEmpty.doc),
  measure: () => structuredClone(fEmpty.next),
  projectFor: fakeProjectFor,
  findRoom: fakeFindRoom,
  controlMenu: structuredClone(fEmpty.doc),
  oldMenu: structuredClone(fEmpty.doc),
 });
 assert.deepEqual(rEmpty, {id: fEmpty.item.id, ok: true, replayed: 2});

 const run = (f, extra = {}) =>
  auditHouse(f.item, f.first, f.doc, f.next, f.order, f.scores, {
   menu: () => structuredClone(f.oldMenu),
   enrich: (_i, d) => d,
   firstPair: () => structuredClone(f.first),
   makeMenu: () => structuredClone(f.doc),
   measure: () => structuredClone(f.next),
   projectFor: fakeProjectFor,
   findRoom: fakeFindRoom,
   controlMenu: f.controlMenu,
   oldMenu: f.oldMaskedMenu,
   ...extra,
  });

 // controlMenu not zeroed on loc_*
 const badCtrlMenu = makeFixture();
 badCtrlMenu.controlMenu.rows[0].features.loc_gap_left = 0.4;
 await assert.rejects(() => run(badCtrlMenu));

 // oldMenu still contains loc_*
 const badOldMenu = makeFixture();
 badOldMenu.oldMaskedMenu.rows[0].features.loc_gap_left = 0;
 await assert.rejects(() => run(badOldMenu));

 // bad control order tie-break (row 1 rule 40 must beat row 0 rule 25)
 const badOrder = makeFixture();
 badOrder.order.control = [0, 1];
 await assert.rejects(() => run(badOrder));

 // base mismatch between first and next
 const badBase = makeFixture();
 badBase.next.base.a = 71;
 await assert.rejects(() => run(badBase));

 // mutated protected project field
 const badProj = makeFixture();
 await assert.rejects(() =>
  run(badProj, {
   projectFor: (p, r) => {
    const out = fakeProjectFor(p, r);
    out.input.roof = 'shed';
    return out;
   },
  }),
 );

 // measure replay mismatch
 const badReplay = makeFixture();
 await assert.rejects(() =>
  run(badReplay, {
   measure: () => {
    const copy = structuredClone(badReplay.next);
    copy.rows[0].hash = 'h-corrupt';
    return copy;
   },
  }),
 );
});

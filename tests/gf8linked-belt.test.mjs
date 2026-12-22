import assert from 'node:assert/strict';
import test from 'node:test';
import {buildBeltBands, repairBeltHouse} from '../tools/hybrid/gf8/linked/belt.mjs';

test('buildBeltBands subtracts full 2D rect including partial vertical overlap', () => {
 const baseZones = [
  {wall: 0, from: 0, to: 10, bottom: 0, top: 3, role: 'accent', material: 'brick', exposed: 20},
  {wall: 1, from: 0, to: 8, bottom: 0, top: 3, role: 'accent', material: 'brick', exposed: 16},
 ];
 const woodStrip = [{wall: 0, from: 4, to: 6, bottom: 0, top: 2, role: 'accent', material: 'wood', exposed: 4}];
 const bands = buildBeltBands(baseZones, woodStrip);
 assert.deepEqual(bands, [
  {wall: 0, from: 0, to: 4, bottom: 0, top: 3, role: 'accent', material: 'brick'},
  {wall: 0, from: 6, to: 10, bottom: 0, top: 3, role: 'accent', material: 'brick'},
  {wall: 0, from: 4, to: 6, bottom: 2, top: 3, role: 'accent', material: 'brick'},
  {wall: 1, from: 0, to: 8, bottom: 0, top: 3, role: 'accent', material: 'brick'},
 ]);
});

test('repairBeltHouse skips non-base houses and refuses when base already has bands', () => {
 const nonBase = repairBeltHouse('h02', {
  ctx: {project: {input: {finish: 'plain'}}, base: {hash: 'B'}},
  linkedRow: {id: 'h02', base: {hash: 'B'}, jobs: []},
 });
 assert.equal(nonBase.skipped, true);

 const withBands = repairBeltHouse('h03', {
  ctx: {
   project: {input: {finish: 'base', secondary: 'brick', bands: [{wall: 0, from: 0, to: 2, bottom: 0, top: 1, role: 'accent', material: 'stone'}]}},
   base: {hash: 'B'},
  },
  linkedRow: {id: 'h03', base: {hash: 'B'}, jobs: []},
 });
 assert.equal(withBands.ok, false);
 assert.equal(withBands.project, null);
 assert.match(withBands.reason, /bands/i);
});

test('repairBeltHouse preserves belt outside entry strip and reports exposed areas', () => {
 const baseProj = {
  input: {finish: 'base', secondary: 'brick', material: 'plaster', colors: {}},
  yard: {garden: '0'},
 };
 const woodProj = {
  input: {finish: 'entry', secondary: 'wood', material: 'plaster', colors: {}},
  yard: {garden: '0'},
 };
 const baseGeom = {
  c: baseProj.input,
  walls: [{index: 0, openings: [{kind: 'entry', u: 5, width: 1.0, b: 0, t: 2.2}]}],
  metrics: {
   finishes: {
    exposedMain: 12,
    walls: [{wall: 0, visible: {main: 6}}],
    zones: [
     {wall: 0, from: 0, to: 10, bottom: 0, top: 3, role: 'accent', material: 'brick', color: '#aa4433', exposed: 20},
     {wall: 1, from: 0, to: 8, bottom: 0, top: 3, role: 'accent', material: 'brick', color: '#aa4433', exposed: 16},
    ],
   },
  },
 };
 const woodGeom = {
  c: woodProj.input,
  walls: baseGeom.walls,
  metrics: {
   finishes: {
    exposedMain: 20,
    walls: [{wall: 0, visible: {main: 8}}],
    zones: [
     {wall: 0, from: 4, to: 6, bottom: 0, top: 3, role: 'accent', material: 'wood', color: '#775533', exposed: 4},
    ],
   },
  },
 };
 const candGeom = {
  c: {...woodProj.input, bands: []},
  walls: baseGeom.walls,
  metrics: {
   finishes: {
    exposedMain: 12,
    walls: [{wall: 0, visible: {main: 6}}],
    zones: [
     {wall: 0, from: 0, to: 4, bottom: 0, top: 3, role: 'accent', material: 'brick', color: '#aa4433', exposed: 8},
     {wall: 0, from: 6, to: 10, bottom: 0, top: 3, role: 'accent', material: 'brick', color: '#aa4433', exposed: 8},
     {wall: 1, from: 0, to: 8, bottom: 0, top: 3, role: 'accent', material: 'brick', color: '#aa4433', exposed: 16},
     {wall: 0, from: 4, to: 6, bottom: 0, top: 3, role: 'accent', material: 'wood', color: '#775533', exposed: 4},
    ],
   },
  },
 };
 const res = repairBeltHouse('h01', {
  ctx: {lib: {}, house: {id: 'h01', card: {style: 1, id: 'h01'}}, project: baseProj, base: {hash: 'B'}},
  linkedRow: {
   id: 'h01',
   base: {hash: 'B'},
   jobs: [{target: 'wood', winner: 0, project: woodProj, trials: [{name: 'wood_entry', ok: true, met: true, hash: 'W'}]}],
  },
  options: () => [{name: 'wood_entry', project: woodProj}],
  evaluate: () => ({ok: true, reason: '', changed: true, hash: 'BELT_H', signals: {checks: [0, 0, 0]}}),
  corpusInspect: (_lib, proj) => ({
   observed: {
    geometry: proj.input.bands ? candGeom : proj.input.finish === 'base' ? baseGeom : woodGeom,
   },
  }),
  check31: () => {},
 });
 assert.equal(res.ok, true);
 assert.equal(res.hash, 'BELT_H');
 assert.equal(res.baseBeltArea, 36);
 assert.equal(res.keptBeltArea, 32);
 assert.equal(res.woodArea, 4);
 assert.equal(res.project.input.bands.length, 3);

 // Negative test: losing one restored band must fail verification.
 const missingBandGeom = {
  ...candGeom,
  metrics: {
   finishes: {
    ...candGeom.metrics.finishes,
    zones: candGeom.metrics.finishes.zones.filter((_, idx) => idx !== 1),
   },
  },
 };
 const resMissing = repairBeltHouse('h01', {
  ctx: {lib: {}, house: {id: 'h01', card: {style: 1, id: 'h01'}}, project: baseProj, base: {hash: 'B'}},
  linkedRow: {
   id: 'h01',
   base: {hash: 'B'},
   jobs: [{target: 'wood', winner: 0, project: woodProj, trials: [{name: 'wood_entry', ok: true, met: true, hash: 'W'}]}],
  },
  options: () => [{name: 'wood_entry', project: woodProj}],
  evaluate: () => ({ok: true, reason: '', changed: true, hash: 'BELT_H', signals: {checks: [0, 0, 0]}}),
  corpusInspect: (_lib, proj) => ({
   observed: {
    geometry: proj.input.bands ? missingBandGeom : proj.input.finish === 'base' ? baseGeom : woodGeom,
   },
  }),
  check31: () => {},
 });
 assert.equal(resMissing.ok, false);
 assert.equal(resMissing.project, null);

 // Negative test: mainLeft == 0 with wood present reports exact main-wall reason.
 const noMainOnEntry = {
  ...candGeom,
  metrics: {
   finishes: {
    ...candGeom.metrics.finishes,
    walls: [{wall: 0, visible: {main: 0}}],
   },
  },
 };
 const resNoMain = repairBeltHouse('h01', {
  ctx: {lib: {}, house: {id: 'h01', card: {style: 1, id: 'h01'}}, project: baseProj, base: {hash: 'B'}},
  linkedRow: {
   id: 'h01',
   base: {hash: 'B'},
   jobs: [{target: 'wood', winner: 0, project: woodProj, trials: [{name: 'wood_entry', ok: true, met: true, hash: 'W'}]}],
  },
  options: () => [{name: 'wood_entry', project: woodProj}],
  evaluate: () => ({ok: true, reason: '', changed: true, hash: 'BELT_H', signals: {checks: [0, 0, 0]}}),
  corpusInspect: (_lib, proj) => ({
   observed: {
    geometry: proj.input.bands ? noMainOnEntry : proj.input.finish === 'base' ? baseGeom : woodGeom,
   },
  }),
  check31: () => {},
 });
 assert.equal(resNoMain.ok, false);
 assert.equal(resNoMain.reason, 'На входной стене нет открытого основного покрытия');

 // Negative test: missing color on kept band when base zone had a color is rejected.
 const noColorGeom = {
  ...candGeom,
  metrics: {
   finishes: {
    ...candGeom.metrics.finishes,
    zones: candGeom.metrics.finishes.zones.map((z, i) => (i === 0 ? {...z, color: undefined} : z)),
   },
  },
 };
 const resNoColor = repairBeltHouse('h01', {
  ctx: {lib: {}, house: {id: 'h01', card: {style: 1, id: 'h01'}}, project: baseProj, base: {hash: 'B'}},
  linkedRow: {
   id: 'h01',
   base: {hash: 'B'},
   jobs: [{target: 'wood', winner: 0, project: woodProj, trials: [{name: 'wood_entry', ok: true, met: true, hash: 'W'}]}],
  },
  options: () => [{name: 'wood_entry', project: woodProj}],
  evaluate: () => ({ok: true, reason: '', changed: true, hash: 'BELT_H', signals: {checks: [0, 0, 0]}}),
  corpusInspect: (_lib, proj) => ({
   observed: {
    geometry: proj.input.bands ? noColorGeom : proj.input.finish === 'base' ? baseGeom : woodGeom,
   },
  }),
  check31: () => {},
 });
 assert.equal(resNoColor.ok, false);
 assert.match(resNoColor.reason, /цвет/i);
});

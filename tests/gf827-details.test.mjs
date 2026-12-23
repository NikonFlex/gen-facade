import test from 'node:test';
import assert from 'node:assert/strict';
import {TARGET_REASON} from '../tools/hybrid/gf823/details.mjs';
import {collectDetails} from '../tools/hybrid/gf827/details.mjs';

test('collectDetails builds details.json map matching gf826 schema for cm=10 and cm=5 rows', () => {
  const items = [
    {id: '621-h01', key: 'k1', project: {input: {id: 'p1'}}},
    {id: '631-h01', key: 'k2', project: {input: {id: 'p2'}}},
  ];
  const docs = {
    '621-h01': {
      id: '621-h01',
      key: 'k1',
      rows: [
        {cm: 10, ok: true, reason: '', changes: [[0, 0]], shifts: [0]},
        {cm: 10, ok: false, reason: TARGET_REASON, changes: [[0, 0]], shifts: [0]},
        {cm: 5, ok: false, reason: 'геометрия; свет', changes: [[0, 0]], shifts: [0.05]},
        {cm: 5, ok: false, reason: 'Потеря света', changes: [[0, 0]], shifts: [0]},
      ],
    },
    '631-h01': {
      id: '631-h01',
      key: 'k2',
      rows: [
        {cm: 10, ok: true, reason: '', changes: [[0, 0]], shifts: [0]},
      ],
    },
  };

  const built = [];
  const projectCalls = [];
  const build = p => {
    built.push(p);
    return {builtFrom: p};
  };
  const projectForFn = (project, row) => {
    projectCalls.push({project, cm: row.cm, shifts: row.shifts});
    return {next: true, cm: row.cm, shifts: row.shifts};
  };
  const diagnoseFn = (_before, _after, reason) => {
    if (reason === TARGET_REASON) return {lost: [{wall: 0, id: 13}], added: []};
    if (reason.split('; ').includes('геометрия')) return {geometry: ['Углы']};
    return {};
  };

  const out = collectDetails(items, item => docs[item.id], {build, projectForFn, diagnoseFn});
  assert.deepEqual(Object.keys(out), ['621-h01', '631-h01']);
  assert.equal(out['621-h01'].length, 4);
  assert.equal(out['631-h01'].length, 1);

  assert.deepEqual(out['621-h01'], [
    {index: 0, reason: ''},
    {index: 1, reason: TARGET_REASON, lost: [{wall: 0, id: 13}], added: []},
    {index: 2, reason: 'геометрия; свет', geometry: ['Углы']},
    {index: 3, reason: 'Потеря света'},
  ]);
  assert.deepEqual(out['631-h01'], [{index: 0, reason: ''}]);

  // Base built lazily once for 621-h01 + 2 diagnosed rows = 3 builds; 0 builds for 631-h01.
  assert.equal(built.length, 3);
  assert.deepEqual(projectCalls.map(c => [c.cm, c.shifts]), [[10, [0]], [5, [0.05]]]);
});

test('collectDetails rejects id/key mismatch and invalid rows', () => {
  const item = {id: '621-h01', key: 'k1', project: {input: {}}};
  const noop = {build: () => ({}), projectForFn: p => p, diagnoseFn: () => ({})};

  assert.throws(() => collectDetails([item], () => ({id: '621-h99', key: 'k1', rows: []}), noop));
  assert.throws(() => collectDetails([item], () => ({id: '621-h01', key: 'wrong', rows: []}), noop));
  assert.throws(() => collectDetails([item], () => ({id: '621-h01', key: 'k1', rows: null}), noop));
});

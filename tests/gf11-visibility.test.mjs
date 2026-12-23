import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import test from 'node:test';
import {diagnose} from '../tools/hybrid/fresh/arch34/facadeStudy.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {samples, visibility} from '../tools/hybrid/gf11/visibility.mjs';

function loadTrainSample() {
 const item = JSON.parse(readFileSync('outputs/gf10/panel.json', 'utf8')).train[0];
 const project = JSON.parse(readFileSync(join(item.dir, 'project.json'), 'utf8'));
 const plan = JSON.parse(readFileSync(join(item.dir, 'plan.json'), 'utf8'));
 return {project, plan};
}

test('samples includes both street endpoints and matches count', () => {
 const c = {plot: {bounds: [-2, 4, 8]}, base: 0.6};
 const s21 = samples(c, 21);
 assert.equal(s21.length, 21);
 assert.deepEqual(s21[0], [-2, -4, 1.0]);
 assert.deepEqual(s21[20], [8, -4, 1.0]);
 const s201 = samples(c, 201);
 assert.equal(s201.length, 201);
 assert.deepEqual(s201[0], s21[0]);
 assert.deepEqual(s201[200], s21[20]);
});

test('visibility with 21 observers matches diagnose rays exactly and supports 201 observers', () => {
 const {project, plan} = loadTrainSample();
 const h = generate(lib, structuredClone(project.input));
 const study = diagnose(h, plan, new Map());
 const expected = Object.fromEntries(study.floors.flatMap(f => f.sight.map(p => [p.id, p.clear])));

 const r21 = visibility(h, plan, 21);
 assert.deepEqual(r21, expected);

 const r201 = visibility(h, plan, 201);
 assert.deepEqual(Object.keys(r201).sort(), Object.keys(expected).sort());
 for (const [id, clear] of Object.entries(r201)) {
  assert.ok(Number.isInteger(clear) && clear >= 0 && clear <= 201, `${id}: ${clear}`);
 }
});

test('visibility validates observer count', () => {
 const {project, plan} = loadTrainSample();
 const h = generate(lib, structuredClone(project.input));
 assert.throws(() => visibility(h, plan, 1), RangeError);
});

import {test} from 'node:test';
import assert from 'node:assert/strict';
import {geometry, studyActions, describe, row, palettes} from '../tools/hybrid/gf9/data.mjs';
import {loadHouse} from '../tools/hybrid/gf5/measure.mjs';
import {setup} from '../tools/hybrid/gf9/engine.mjs';

test('independent axes include joint width, head and linked change',()=>{
 assert.equal(geometry.length,31);
 assert.equal(studyActions.length,36);
 assert.equal(new Set(studyActions.map(a=>JSON.stringify(a))).size,36);
 assert.ok(studyActions.some(a=>a.dw===20&&a.up===30&&a.scope===1));
 assert.equal(palettes.length,6);
});

test('missing contrast cannot earn full finish',()=>{
 const f={main:'#ffffff',trim:'#000000',mainShare:1,material:'plaster',contrast:null};
 assert.equal(row({ok:true,...f}).finish.plaster,70);
 assert.equal(row({ok:true,...f,contrast:.5}).finish.plaster,100);
 assert.deepEqual(row({ok:false,reason:'geometry'}),{ok:false,reason:'geometry'});
});

test('features represent the original house and exclude measured candidates',()=>{
 const house=loadHouse({id:'h01',dir:'outputs/gf833/source/houses/h01'});
 const state=setup(house);
 const orig=structuredClone(state.ctx.project);
 const d=describe(state);
 assert.deepEqual(state.ctx.project,orig);
 assert.equal(d.previews.length,31);
 assert.ok(d.features.every(Number.isFinite));
 assert.ok(d.nodes.length>0&&d.nodes.every(xs=>xs.every(Number.isFinite)));
 assert.ok(d.previews.every(p=>!('ok' in p)&&!('lux' in p)));
});

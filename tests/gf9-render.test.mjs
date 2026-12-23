import {test} from 'node:test';
import assert from 'node:assert/strict';
import {sheetFor} from '../tools/hybrid/gf9/render.mjs';
import {openHouse,row} from '../tools/hybrid/gf9/data.mjs';
import {trial} from '../tools/hybrid/gf9/engine.mjs';

test('render rejects a stale successful drawing',()=>{
 const state=openHouse({source:'h01',dir:'outputs/gf833/source/houses/h01'});
 const raw={dw:0,up:0,scope:0,theme:7,material:'brick'};
 const good=row(trial(state,raw));
 assert(good.ok);
 const selected={raw,hash:good.hash,lux:good.lux,a:good.a};
 assert.match(sheetFor(state,selected),/<svg/);
 assert.throws(()=>sheetFor(state,{...selected,hash:'wrong'}));
});

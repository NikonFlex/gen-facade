import test from 'node:test';
import assert from 'node:assert/strict';
import {book,inspect,verify} from '../tools/hybrid/gf11/scan.mjs';
import {panels} from '../tools/hybrid/gf11/menu.mjs';
import {read} from '../tools/hybrid/gf88/scan.mjs';

test('different catalogs and reference can only reuse identical inputs',()=>{
 const fixed=[[{u:10}]];
 const b=book({control:[{fixed,tag:'size'}],design:[{fixed,tag:'seed'},{fixed:[[{}]],tag:'shift'}]},fixed);
 assert.deepEqual(b.groups,{control:[0],design:[0,1],base:[0]});
 assert.equal(b.options.length,2);
 assert.equal(b.options[0].tag,'seed');
});

test('reject duplicate hashes and keys',()=>{
 const items=[{id:'a',key:'a',hash:'a'},{id:'b',key:'b',hash:'a'}];
 assert.throws(()=>verify(items));
 assert.throws(()=>verify([items[0],{...items[1],key:'a',hash:'b'}]));
 assert.doesNotThrow(()=>verify([{id:'a',key:'a',hash:'a'}]));
 assert.equal(panels().main.length,48);
});

test('measures a training case without feeding windows back to the proposer',()=>{
 const item=read('outputs/gf10/panel.json').train[0];
 const d=inspect(item);
 assert.equal(d.scene.input.fixed,null);
 assert.equal(d.groups.base.length,1);
 assert.ok(d.options.some(o=>o.result.ok));
 assert.ok(d.options.every(o=>o.result.ok||o.result.reason));
});

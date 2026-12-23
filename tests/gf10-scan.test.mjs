import test from 'node:test';
import assert from 'node:assert/strict';
import {book,panels,paint} from '../tools/hybrid/gf10/scan.mjs';
test('overlap between catalogues is evaluated once per unique layout',()=>{
 const a={fixed:[[{kind:'window',u:1}]]},b={fixed:[[{kind:'window',u:2}]]};
 const c=book({design:[a,b],edit:[b,b],axes:[a]});
 assert.equal(c.options.length,2);
 assert.deepEqual(c.groups,{design:[0,1],edit:[1],axes:[0]});
});
test('all panels have 48 unique plans',()=>{
 const all=Object.values(panels()).flat();
 assert.equal(all.length,144);
 assert.equal(new Set(all.map(i=>i.key)).size,all.length);
});
test('the treatment is applied identically with no inherited color',()=>{
 const base={input:{theme:23,colors:{walls:'red'},fixed:[[]]}};
 const p=paint(base,[[{u:1}]],'wood');
 assert.deepEqual(p.input,{theme:17,material:'wood',colors:{},fixed:[[{u:1}]]});
 assert.equal(base.input.colors.walls,'red');
});

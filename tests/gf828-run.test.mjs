import test from 'node:test';
import assert from 'node:assert/strict';
import {anchors, additions, panel, projectFor} from '../tools/hybrid/gf828/run.mjs';
const {generate}=await import('../tools/hybrid/fresh/synth/core.mjs');
const {lib,read}=await import('../tools/hybrid/gf88/scan.mjs');

test('only new supported attachment sites trigger a retry, with the original placement list',()=>{
 const parts=[{id:45,wall:0,opening:1},{id:17,wall:1},{id:55,wall:0,opening:1}];
 const sites=anchors([...parts,...parts]);
 assert.deepEqual(sites,[[45,0,1],[17,1,null]]);
 const added=(code,wall,opening=null)=>({code,wall,opening});
 const doc={rows:Array.from({length:5},()=>({ok:false,reason:'x',cm:10,repair:null}))};
 const details=[added(45,1,2),added(45,1,1),added(17,2),added(17,1),added(55,1,1)].map((a,index)=>({index,added:[a]}));
 assert.deepEqual(additions(doc,details,sites).map(x=>x.source),[1,3]);
 assert.throws(()=>additions(doc,details.slice(1),sites));
});

test('new shutter openings and new beam walls disappear without removing the originals',()=>{
 const items=panel();
 for(const id of ['631-h34','631-h35']){
  const item=items.find(i=>i.id===id);
  const doc=read('outputs/gf827/test/'+id+'.json');
  const sites=anchors(generate(lib,structuredClone(item.project.input)).decor.parts);
  const rows=additions(doc,read('outputs/gf827/details.json')[id],sites).filter(r=>r.cm===10);
  assert(rows.length);
  const expected=sites.map(String).sort();
  const actual=r=>anchors(generate(lib,projectFor(item.project,r).input).decor.parts).map(String).sort();
  assert(rows.some(r=>JSON.stringify(actual(r))===JSON.stringify(expected)&&
   JSON.stringify(actual(doc.rows[r.source]))!==JSON.stringify(expected)),id);
 }
});

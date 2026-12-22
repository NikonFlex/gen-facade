import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

export function validate(doc,project,repeat) {
 assert.deepEqual(doc.project,project);
 let replayed=0;
 doc.groups.forEach((xs,g)=>xs.forEach(({label,...row},i)=>{
  assert.ok(label);
  if(!row.ok) {
   assert.equal(row.ok,false);
   assert.ok(row.reason.trim());
   assert.equal(row.patch,null);
   return;
  }
  assert.ok(row.hash);
  assert.deepEqual(repeat(g,i),row,doc.id+' '+label);
  replayed++;
 }));
 return replayed;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url) {
 const {context,evaluate}=await import('./engine.mjs');
 const {applyPatch}=await import('../gf8/gallery/patch.mjs');
 for(const id of process.argv.slice(2)) {
  const ctx=context(id);
  const doc=JSON.parse(readFileSync('outputs/gf85/rows/'+id+'.json'));
  assert.equal(doc.id,id);
  assert.deepEqual(doc.groups.map(xs=>xs.length),[7,6,7]);
  const replayed=validate(doc,ctx.project,(g,i)=>{
   const t=evaluate(ctx,g,i);
   assert.ok(t.ok);
   const p=applyPatch(ctx.project,t.patch);
   for(const k of ['plan','points','rooms','width','depth','floors','level','roles'])
    assert.deepEqual(p.input[k],ctx.project.input[k]);
   if(g!==2) assert.deepEqual(p.input.fixed,ctx.project.input.fixed);
   assert.deepEqual({...p.yard,garden:null},{...ctx.project.yard,garden:null});
   if(g!==0) assert.equal(p.input.roof,ctx.project.input.roof);
   if(t.facts.roofChanged) assert.ok(t.facts.covered);
   assert.ok(t.signals.living>=ctx.base.signals.living*.95-1e-6);
   assert.ok(t.signals.privateRays<=ctx.base.signals.privateRays);
   assert.equal(t.rules.length,12);
   return t;
  });
  console.log(JSON.stringify({id,replayed}));
 }
}

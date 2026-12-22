import assert from 'node:assert/strict';
import {writeFileSync,readdirSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {loadHouse} from '../gf5/measure.mjs';
import {createContext,evaluate} from '../gf8/engine.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {compareWall} from '../gf810/composition.mjs';
import {root,linked} from './render.mjs';

export function verifyProject(base,project,s){
 const {w,before,wall,config}=s;
 const ys=project.input.fixed[w];
 assert.deepEqual(before,base.input.fixed[w]);
 const i=linked(before,config)[0][0];
 assert.ok(Math.abs(ys[i].u-before[i].u-.10)<1e-6);
 assert.deepEqual(compareWall(before,ys,wall,config),[]);
 const expected=structuredClone(base);
 expected.input.fixed[w].forEach((o,j)=>{if(o.kind==='window')o.u=ys[j].u});
 assert.deepEqual(project,expected);
}

function audit(checked,decisions,repairs){
 const results=[];
 let ctx;
 for(const {key,net} of decisions){
  const [id,w]=key;
  const [r,...others]=checked.filter(v=>v.key.join()===key.join());
  assert.equal(others.length,0);
  assert.equal(r.name,net.pick??'third');
  if(!r.ok){
   const [trace,...more]=repairs.filter(v=>v.key.join()===key.join());
   assert.equal(more.length,0);
   assert.ok(trace.attempts.length&&trace.attempts.every(t=>!t.ok&&t.reason));
   results.push({...trace,name:r.name,ok:false,reason:r.reason});
   continue;
  }
  const name=id.slice(4);
  if(ctx?.house.id!==name)ctx=createContext(lib,loadHouse({id:name,dir:root+'series/source/houses/'+name}));
  const s=read(root+'hold/'+id+'.json').samples.find(s=>s.w===w);
  verifyProject(ctx.project,r.project,s);
  const out=evaluate(ctx,r.project,['window']);
  assert.ok(out.ok&&out.changed);
  assert.equal(out.hash,r.hash);
  assert.equal(out.signals.living,r.after);
  assert.deepEqual([ctx.base.signals.privateRays,out.signals.privateRays],r.rays);
  results.push({key,name:r.name,ok:true,light:ctx.base.signals.light,rays:r.rays[0],
   after:out.signals.light,afterRays:r.rays[1],hash:r.hash});
 }
 assert.equal(results.length,checked.length);
 assert.equal(results.filter(r=>!r.ok).length,repairs.length);
 return results;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const collect=dir=>readdirSync(root+dir).filter(f=>f.endsWith('.json')).flatMap(f=>read(root+dir+'/'+f));
 const {simulation}=read(root+'diagnostics.json');
 const rows=audit(collect('checked'),simulation.decisions,collect('repair'));
 writeFileSync(root+'audit.json',JSON.stringify(rows,null,2));
 console.log('verified',rows.length,'accepted',rows.filter(r=>r.ok).length);
}

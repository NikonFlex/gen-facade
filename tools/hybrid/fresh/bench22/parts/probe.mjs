import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
import {inventory,assemblies,capFits} from './audit.mjs';

const synth=name=>import(pathToFileURL(resolve('tools/hybrid/fresh/synth',name+'.mjs')));
const {generate}=await synth('core');
const {example21}=await synth('examples21');
const read=path=>JSON.parse(readFileSync(path));
const lib=read(process.argv[2]);
const cards=read(process.argv[3]).cards;
const rows=inventory(),applied=r=>r.status==='applied';
const report={examples:0,cards:0,usage:{},walls:{},shutters:{}};
const groups={shaft:[114,115],water:[109,111,116,117,118,119],pilaster:[5,6,7]};
const anchors={shaft:114,water:117,pilaster:5};
const build=input=>generate(lib,structuredClone(input));
function example({id}){
 const input=example21(id),h=build(input);
 assert(h.decor.log.some(r=>r.id===id&&applied(r)),id);
 report.examples++;
 if(id<45||id>48)return;
 const pair=build({...input,decor:{required:[37,id]}});
 const parts=pair.decor.parts.filter(p=>p.id===id);
 const keys=new Set(parts.map(p=>p.wall+'@'+p.opening));
 assert(parts.every(p=>pair.walls[p.wall].openings[p.opening]?.kind==='window'));
 const trim=pair.decor.parts.filter(p=>p.id===37);
 const framed=new Set(trim.map(p=>p.wall+'@'+p.opening));
 const shared=[...keys].filter(k=>framed.has(k));
 assert(shared.length);
 report.shutters[id]={windows:keys.size,withTrim:shared.length};
}
function observe(c){
 const h=build(c.input);
 assert.deepEqual(h.decor.log,c.log,c.id);
 report.cards++;
 for(const n of c.input.decor.items){
  const r=report.usage[n]??={requested:0,houses:0,records:0};
  r.requested++;
  const active=h.decor.log.filter(t=>applied(t)&&t.id===n);
  r.records+=active.length;
  if(active.length)r.houses++;
 }
 for(const [name,ids] of Object.entries(groups)){
  if(!c.applied.includes(anchors[name]))continue;
  const items=[...new Set([...c.input.decor.items,...ids])];
  const b=build({...c.input,decor:{...c.input.decor,items}});
  assert.deepEqual(b.walls.map(w=>w.openings),h.walls.map(w=>w.openings));
  const result=assemblies(b.decor.log,ids);
  if(name==='shaft')for(const wall of result.complete)assert(capFits(b.decor.parts,wall));
  (report.walls[name]??={})[c.id]=result;
 }
}
function summary(byCard){
 const entries=Object.entries(byCard);
 const refs=k=>entries.flatMap(([id,r])=>r[k].map(w=>id+'@'+w));
 return {houses:entries.length,complete:refs('complete').length,partial:refs('partial')};
}
assert.equal(cards.length,120);
assert.equal(new Set(cards.map(c=>c.id)).size,120);
rows.forEach(example);
cards.forEach(observe);
report.summary=Object.fromEntries(Object.entries(report.walls).map(([k,v])=>[k,summary(v)]));
console.log(JSON.stringify(report,null,2));

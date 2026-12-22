import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {check31} from '../fresh/synth/check31.mjs';
import {lab} from '../fresh/synth/colour.mjs';
import {generate} from '../fresh/synth/core.mjs';
import {evaluate} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {diagnostics} from '../gf85/quality.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {decorFlags} from '../gf811/decor.mjs';
import {raster} from '../gf815/eyes.mjs';
import {minimum} from './audit.mjs';
import {grade,panel,root,score,start} from './scan.mjs';
import {facts,makeProject,verifyZones} from './surface.mjs';

const option={theme:17,material:'wood',reduce:false};
const minimumDelta=.10;
const build=p=>generate(lib,structuredClone(p.input));

export function selected(row){
 return row.allowed===false&&row.belt===true&&row.job===option.material&&row.methods.oracle.s<100;
}

export function paintBelts(project,direct){
 const result=structuredClone(project),c=result.input;
 assert.equal(c.finish,'base');
 assert.equal(c.bands?.length??0,0,'У дома есть отдельные полосы');
 const zones=direct.metrics.finishes.zones;
 assert.equal(zones.length,direct.walls.length);
 c.finish='plain';
 c.bands=zones.map(({wall,from,to,bottom,top,material,role},i)=>{
  assert.equal(wall,i);
  assert.equal(role,'accent');
  assert.equal(material,c.secondary);
  assert.deepEqual([from,to,bottom,top],[0,direct.walls[i].length,0,direct.c.level]);
  return {wall,from,to,bottom,top,material,role:'roof'};
 });
 return result;
}

// The same geometry must appear in both actual renders, including the trim attachments.
export function verifyBelts(direct,h){
 assert.equal(direct.c.finish,'base');
 assert.equal(h.c.finish,'plain');
 for(const k of ['material','secondary','theme'])assert.equal(h.c[k],direct.c[k],k);
 for(const k of ['colors','decor','walls','planes'])assert.deepEqual(h[k],direct[k],k);
 const original=direct.metrics.finishes.zones,after=h.metrics.finishes.zones;
 assert.equal(original.length,after.length);
 assert.equal(after.length,h.walls.length);
 after.forEach((z,i)=>{
  const prior=original[i];
  assert.equal(prior.role,'accent');
  assert.equal(z.role,'roof');
  assert.equal(z.color,h.colors.roof);
  assert.notEqual(z.color,prior.color);
  for(const k of ['wall','from','to','bottom','top','material','exposed','points','behind'])
   assert.deepEqual(z[k],prior[k],k);
  assert(z.exposed>0);
 });
}

export function assess(h){
 const f=facts(h);
 const main=lab(f.main);
 const beltDelta=Math.hypot(...lab(h.colors.roof).map((v,i)=>v-main[i]));
 const metrics={beltDelta,contrast:f.contrast,minimum:minimum(h,f.wall)};
 if(beltDelta<minimumDelta)
  return {...metrics,ok:false,reason:'Слабый контраст пояса с основным покрытием'};
 return {...metrics,ok:true,...score(option.material,f)};
}

function checkCandidate(state,h,signals){
 const {ctx,before,base}=state;
 check31(h,before);
 assert.deepEqual(h.walls,before.walls);
 assert.deepEqual(h.planes,before.planes);
 assert.deepEqual(decorFlags(before,h),[]);
 const geometry=x=>x.decor.parts.map(({color,...rest})=>rest);
 assert.deepEqual(geometry(h),geometry(before));
 for(const k of ['living','privateRays','checks','outlets','gardenHash','applied'])
  assert.deepEqual(signals[k],ctx.base.signals[k],k);
 const flags=base.flags.slice(0,6);
 flags[5]=true;
 const q=diagnostics(flags.map(pass=>({pass})),h);
 return {a:q.a,reason:grade(base.flags,q.rules.map(r=>r.pass))};
}

function pair(direct,h){
 const wall=facts(h).wall,w=h.walls[wall];
 const height=Math.max(...w.top.map(p=>p[1]),h.c.level*h.c.floors+h.c.rise);
 const box=[40+Math.ceil(w.length*40),40+Math.ceil(height*40)];
 return [direct,h].map(model=>raster(model,wall,box));
}

function probe(item){
 const state=start(item);
 const p=makeProject(item.project,option,state.before);
 const direct=build(p);
 verifyZones(state.before,direct,option);
 const proposal=paintBelts(p,direct);
 const ev=evaluate(state.ctx,proposal,['theme','material','finish']);
 if(!ev.ok)return {ok:false,reason:ev.reason};
 const h=build(proposal);
 verifyBelts(direct,h);
 const q=checkCandidate(state,h,ev.signals);
 if(q.reason)return {ok:false,reason:q.reason};
 return {a:q.a,...assess(h),images:pair(direct,h)};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [split]=process.argv.slice(2);
 assert(['diag','test'].includes(split),'Укажите diag или test');
 const batch=panel(split);
 const rows=read(root+split+'.json').cases.filter(selected);
 assert.equal(new Set(rows.map(r=>r.id)).size,rows.length);
 const cases=rows.map(({id,methods})=>{
  const item=batch.find(x=>x.id===id);
  assert(item&&item.project.input.finish==='base',id);
  const result=probe(item);
  console.log(id,methods.oracle.s,result.s,result.reason);
  return {id,prior:methods.oracle.s,...result};
 });
 save(root+'belt-'+split+'.json',{cases});
}

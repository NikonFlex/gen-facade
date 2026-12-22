import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {check31} from '../fresh/synth/check31.mjs';
import {generate} from '../fresh/synth/core.mjs';
import {evaluate} from '../gf8/engine.mjs';
import {save} from '../gf82/run.mjs';
import {diagnostics} from '../gf85/quality.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {decorFlags} from '../gf811/decor.mjs';
import {raster} from '../gf815/eyes.mjs';
import {assess,paintBelts,verifyBelts} from './belt.mjs';
import {grade,panel,root,score,start,themes} from './scan.mjs';
import {facts,makeProject,verifyZones} from './surface.mjs';

const material='brick';
const contactLimit=.25;
const beltLimit=.10;
const build=project=>generate(lib,structuredClone(project.input));

export function selectHomes(cases){
 const ids=cases.filter(({job,net})=>job===material&&net.s===100&&
  Number.isFinite(net.minimum)&&net.minimum<contactLimit).map(row=>row.id);
 return [...new Set(ids)];
}

export function tryPalette(attempt){
 const [first,second]=themes[material];
 const result=attempt(first);
 if(Number.isFinite(result.beltDelta)&&result.beltDelta<beltLimit)
  return {theme:second,...attempt(second)};
 return {theme:first,...result};
}

export function assessBrick(h){
 // Only the contact measurements and belt guard are shared with the wood experiment.
 const measured=assess(h);
 const {contrast,minimum,beltDelta}=measured;
 const {s,share,reason}=score(material,facts(h));
 const issues=[];
 if(!measured.ok)issues.push(measured.reason);
 if(minimum===null||minimum<contactLimit)issues.push('Слабый контраст у отдельного окна');
 if(reason)issues.push(reason);
 return {s,share,contrast,minimum,beltDelta,ok:!issues.length&&s===100,reason:issues.join('. ')};
}

function verifyHouse({before,base,ctx},h,signals){
 check31(h,before);
 for(const key of ['walls','planes'])assert.deepEqual(h[key],before[key]);
 assert.deepEqual(decorFlags(before,h),[]);
 const geometry=house=>house.decor.parts.map(({color,...shape})=>shape);
 assert.deepEqual(geometry(h),geometry(before));
 for(const k of ['living','privateRays','checks','outlets','gardenHash','applied'])
  assert.deepEqual(signals[k],ctx.base.signals[k],k);
 const flags=[...base.flags.slice(0,5),true];
 const q=diagnostics(flags.map(pass=>({pass})),h);
 return {a:q.a,reason:grade(base.flags,q.rules.map(rule=>rule.pass))};
}

function images(direct,h){
 const index=facts(h).wall,wall=h.walls[index];
 const height=Math.max(h.c.level*h.c.floors+h.c.rise,...wall.top.map(([,y])=>y));
 const box=[wall.length,height].map(length=>40+Math.ceil(40*length));
 return [raster(direct,index,box),raster(h,index,box)];
}

function probe(state,theme){
 const option={theme,material,reduce:false};
 const project=makeProject(state.ctx.project,option,state.before);
 const direct=build(project);
 verifyZones(state.before,direct,option);
 const proposal=paintBelts(project,direct);
 const ev=evaluate(state.ctx,proposal,['theme','material','finish']);
 if(!ev.ok)return {ok:false,reason:ev.reason};
 const h=build(proposal);
 verifyBelts(direct,h);
 const q=verifyHouse(state,h,ev.signals);
 const result={...assessBrick(h),a:q.a,images:images(direct,h)};
 return q.reason?{...result,ok:false,reason:q.reason}:result;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const batch=panel('test');
 const cases=selectHomes(read(root+'gallery.json').cases).map(id=>{
  const item=batch.find(x=>x.id===id);
  assert(item&&item.project.input.finish==='base',id);
  const state=start(item);
  const result=tryPalette(theme=>probe(state,theme));
  console.log(id,result.ok,result.s,result.minimum,result.beltDelta,result.reason);
  return {id,...result};
 });
 save(root+'brick.json',{cases});
}

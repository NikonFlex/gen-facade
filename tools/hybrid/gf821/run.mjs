import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {install} from './install.mjs';

install();
const {generate}=await import('../fresh/synth/core.mjs');
const {catalog21}=await import('../fresh/synth/registry21.mjs');
const {loadHouse}=await import('../gf5/measure.mjs');
const {lib}=await import('../gf88/scan.mjs');
const {attach,setup,trial}=await import('../gf820/scan.mjs');
const {why}=await import('../gf820/why.mjs');
const {frame,capture,codes,persist,root,mark}=await import('./frames.mjs');
const names=new Map(catalog21.map(([id,,,label])=>[id,label]));
const mounts={flowers:'крепление ниже на 12 см',caps:'крепление выше на 16 см',
 shutters:'створки в сложенном виде'};

export function search(base,job,attempt){
 const trials=[];
 let best={result:base};
 function phase(repair){
  for(const scale of [1,.75])for(const code of codes[job]){
   if(best.result.s===100)return best;
   if(repair&&code===47)continue;
   const candidate={code,scale,repair};
   const result=attempt(candidate);
   const proposal={...candidate,result};
   trials.push(proposal);
   if(result.ok){
    assert(result.a===base.a&&result.s>=0&&result.s<=100);
    if(result.s>best.result.s)best=proposal;
   }else assert(result.reason);
  }
  return best;
 }
 const standard=phase(false);
 return {trials,standard,repair:phase(true)};
}

export function panel(){
 return Array.from({length:48},(_,i)=>{
  const id='h'+String(i+1).padStart(2,'0');
  const house=loadHouse({id,dir:root+'series/source/houses/'+id});
  const key=JSON.stringify(house.plan.pts.map(pt=>pt.map(x=>+x.toFixed(6))));
  return {id:'601-'+id,key,house,project:house.project};
 });
}
export function mounting(project,action){
 if(!action.repair)return project;
 return {...project,input:{...project.input,gf821:action.code}};
}
function attempt(state,job,action){
 const {ctx}=state;
 const project=mounting(ctx.project,action);
 const result=trial({...state,ctx:{...ctx,project}},job,action);
 if(!result.ok){
  const before=action.repair?{...state.before,c:{...state.before.c,gf821:action.code}}:state.before;
  result.note=why(before,state.wall,action.code,action.scale,result.reason);
 }
 return result;
}
function stage(data,state,job,a){
 const {before,ctx,wall}=state;
 if(!a.code)return {...capture(data,before,wall,{kind:'base',job,audit:true}),
  s:a.result.s,a:a.result.a,loss:0,label:'Исходный дом'};
 const kind=a.repair?'repair':'standard';
 const p=attach(mounting(ctx.project,a),a,wall);
 const h=generate(lib,structuredClone(p.input));
 const view=capture(data,h,wall,{job,kind,audit:true});
 assert.equal(view.indices.filter(i=>data.samples[i].yes).length,a.result.covered);
 const scale=a.scale===1?'100%':'75%';
 const label=names.get(a.code)+' · '+scale+(a.repair?' · '+mounts[job]:'');
 return {...view,s:a.result.s,a:a.result.a,loss:a.result.loss,label};
}
function outcome(stage,trials,repair){
 const errors=trials.filter(t=>t.repair===repair&&!t.result.ok);
 const notes=[...new Set(errors.map(t=>t.result.note))];
 const reason=stage.s===100?'Оформлены все окна на стене входа.':
  (notes.join('. ')||'Оформлена только часть ряда')+'.';
 return {...stage,reason};
}
function runJob(state,job,data){
 const {before,nodes,wall}=state;
 const total=nodes.length,covered=nodes.filter(n=>mark(before,wall,n.index,job)).length;
 const baseScore={s:total?100*covered/total:0,a:state.base.a};
 const base=stage(data,state,job,{result:baseScore});
 base.reason=base.s===100?'Просьба уже выполнена.':covered?'Часть окон уже оформлена.':'';
 const {standard,repair,trials}=search(baseScore,job,a=>attempt(state,job,a));
 const normal=standard.code?stage(data,state,job,standard):base;
 const improved=repair.repair?stage(data,state,job,repair):normal;
 return {job,trials,base,standard:outcome(normal,trials,false),repair:outcome(improved,trials,true)};
}
export function run(item){
 const state=setup(item),data=frame(item);
 data.wall=state.wall;
 data.light=state.light;
 data.jobs=Object.keys(codes).map(job=>runJob(state,job,data));
 return data;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const [part='0',total='1']=process.argv.slice(2);
 for(const [i,item] of panel().entries())
  if(i%+total===+part)persist('test',run(item));
}

// F23. Независимое исполнение цепочек из расчёта на Python в редакторе.
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {base,replay,fit,cap,edit} from './workshop.mjs';
import {capture,restore} from './workshop_file.mjs';

const windows=state=>state.rows.flatMap(r=>r.windows);
const axes=state=>windows(state).map(({id,offset,width})=>[id,offset,width]);
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
function measure(state,aims,tol){
 const cuts=windows(state);
 assert.equal(aims.length,cuts.length);
 return cuts.filter(({low,high,limit},i)=>{
  assert(low>=0&&high<=limit+1e-8&&high-low>=.30-1e-8);
  const a=aims[i];
  return a&&Math.max(Math.abs(low-a[0]),Math.abs(high-a[1]))*1000<=tol+1e-6;
 }).length;
}
function apply(context,spec,point,project){
 const {key,inputs,aims}=context;
 const options={mode:'given',step:3,width:1.2,rule:spec.rule};
 const permitted=['one','row','floor','house'].slice(0,spec.depth);
 const initial=base(inputs,options);
 for(const cmd of point.changes){
  assert(permitted.includes(cmd.scope)&&cmd.fit===project);
  for(const x of [cmd.low,cmd.high])assert(Math.abs(x*1000/spec.step-Math.round(x*1000/spec.step))<1e-7);
 }
 const state=replay(inputs,options,point.changes);
 assert.deepEqual(axes(state),axes(initial));
 assert.equal(measure(state,aims,spec.tol),point.hits,key);
 assert.equal(state.refused.length,0);
 if(!project)assert.equal(state.adjusted.length,0);
 return options;
}
function roundtrip(context,options,changes){
 const {key,inputs}=context;
 const source={key,hash:hash(JSON.stringify(inputs)),options};
 const record={changes,palette:'chalk',profile:'wide'};
 const doc=capture(source,inputs,record);
 const out=restore(source,inputs,JSON.parse(JSON.stringify(doc)));
 assert.deepEqual(out,record);
}
function audit(stem){
 const data=readFileSync('tmp/hybrid/fresh/edits/'+stem+'.jsonl');
 const result={sha256:hash(data),cases:0,trials:0,paths:0,commands:0,roundtrips:0};
 for(const text of String(data).trim().split('\n')){
  const context=JSON.parse(text);
  result.cases++;
  for(const spec of context.trials){
   result.trials++;
   const points=Object.entries(spec.points);
   for(const [budget,point] of points){
    assert.equal(+budget,point.changes.length);
    const options=apply(context,spec,point,stem==='projected');
    result.paths++;result.commands+=point.changes.length;
    if(stem!=='twins'&&point===points.at(-1)[1]){
     roundtrip(context,options,point.changes);
     result.roundtrips++;
    }
   }
  }
 }
 return result;
}
function projectedBase(inputs){
 const rows=inputs.map(r=>({...r,windows:r.windows.map((w,j)=>{
  const limit=cap(r,w),[low,high]=fit(.9,2.1,limit);
  return {...w,limit,low,high,id:r.side+'1.'+(j+1),adjusted:high<2.1};
 })}));
 return {rows,skips:[],refused:[],adjusted:windows({rows}).filter(w=>w.adjusted).map(w=>w.id)};
}
function slopes(){
 const bytes=readFileSync('tmp/hybrid/fresh/edits/slopes.json');
 const cases=[];
 const options={mode:'given',step:3,width:1.2,rule:'fixed'};
 for(const test of JSON.parse(bytes)){
  const {edge,inputs,aims}=test;
  const accepted=edge>=2.1;
  if(!accepted)assert.throws(()=>base(inputs,options),/Начальная высота/);
  const initial=accepted?base(inputs,options):projectedBase(inputs);
  for(const trial of test.trials){
   const hits=[];
   for(const p of Object.values(trial.points)){
    let current=initial;
    for(const cmd of p.changes){
     current=edit(current,cmd);
     assert.equal(current.refused.length,0);
    }
    assert.deepEqual(axes(current),axes(initial));
    assert.equal(measure(current,aims,trial.tol),p.hits);
    hits.push({count:p.changes.length,hits:p.hits,adjusted:current.adjusted?.length??0});
   }
   cases.push({edge,accepted,fit:trial.fit,tol:trial.tol,hits});
  }
 }
 return {sha256:hash(bytes),cases};
}
const results={plans:audit('plans'),twins:audit('twins'),projected:audit('projected'),slopes:slopes()};
assert.equal(results.plans.trials,640);
assert.equal(results.projected.trials,640);
assert.equal(results.twins.trials,3072);
console.log(results);
writeFileSync('docs/hybrid/edit-replay.json',JSON.stringify(results,null,2)+'\n');

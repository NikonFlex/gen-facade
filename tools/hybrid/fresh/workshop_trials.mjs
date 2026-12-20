// Проверочная матрица F17. Передавать результат через stdout в локальный JSONL.
import {readFileSync} from 'node:fs';
import {base,edit,details,replay} from './workshop.mjs';
import assert from 'node:assert/strict';
const read=k=>JSON.parse(readFileSync('tmp/hybrid/fresh/viewer/workshop/'+k+'.json'));
function* settings(mode){
 for(const rule of ['fixed','proportional']){
  const steps=mode==='blind'?[2.4,3,3.6,4.2]:[3];
  for(const step of steps)for(const width of mode==='blind'?[1.2,1.8]:[1.2]){
   yield {mode,rule,step,width};
  }
 }
}
function* changes(state){
 const id=state.rows.flatMap(r=>r.windows)[0].id;
 yield null;
 for(const scope of ['one','row','floor','house']){
  yield {id,scope,low:.55,high:2.55,fit:false};
  for(const fit of [false,true])yield {id,scope,low:2.55,high:3.3,fit};
 }
}
function run(key,opt){
 const rows=read(key+'-'+opt.mode);
 const state=base(rows,opt);
 for(const request of changes(state)){
  const result=request?edit(state,request):state;
  if(!result.refused.length)assert.deepEqual(replay(rows,opt,request?[request]:[]),result);
  else assert.deepEqual(result.rows,state.rows);
  for(const trim of ['wide','flat','bare']){
   const {rows,refused,skips}=details(result,trim);
   console.log(JSON.stringify({key,opt,request,trim,rows,refused,skips}));
  }
 }
}
for(const key of Object.keys(read('projects'))){
 for(const mode of ['blind','given'])for(const opt of settings(mode))run(key,opt);
}

import assert from 'node:assert/strict';
import {rankFacades} from '../fresh/arch35/facade.mjs';
import {variants} from '../fresh/arch35/refine.mjs';
import {refineGrid} from '../fresh/arch37/catalogue.mjs';
import {lib} from '../gf88/scan.mjs';
import {compile,refine} from './engine/index.mjs';
import {grammar,randomDigits,choose,promptFor} from './grammar.mjs';
import {evaluate,select} from './judge.mjs';

export const K=9;
export function budget(house,brief){
 const trials=[];
 function attempt(program,build){
  if(trials.length>=K)throw new RangeError('Бюджет исчерпан');
  const slot=trials.length+1;
  const trial={slot,program};
  trials.push(trial);
  const {svg,...result}=build();
  assert.ok(Number.isInteger(result.calls)&&result.calls>=0&&result.calls<=2);
  Object.assign(trial,{result,...evaluate(house,brief,result)});
  return trial;
 }
 function finish(method){
  return {brief,method,trials,...select(house,brief,trials)};
 }
 return {trials,attempt,finish};
}

function nativeInputs(house){
 const {roof,gableForm,decor,finish}=house.project.input;
 const base={style:null,native:true,decor,finish,roof:{type:roof,form:gableForm??null},ops:[]};
 const order=roof==='gable'?'gable':'entry';
 return [{...base,composition:'balanced',rhythm:'regular',order:'observe'},
  ...['balanced','quiet','open'].flatMap(composition=>['regular','paired']
   .map(rhythm=>({...base,composition,rhythm,order})))];
}

function refineTrial(house,program,fixed){
 let snapped;
 try{snapped=refineGrid(fixed)}
 catch(e){
  if(e.constructor!==Error)throw e;
  return {ok:false,reason:e.message,calls:0,diagnostics:[{code:'GRID_CHECK',direction:'Согласовать размеры'}]};
 }
 return refine(lib,house,program,snapped);
}
function native(house,brief){
 const bank=budget(house,brief),scenes=[],rows=[];
 for(const program of nativeInputs(house)){
  let scene,study;
  const hooks={onHouse:h=>{scene=h},onStudy:s=>{study=s}};
  const {result}=bank.attempt(program,()=>compile(lib,house,program,hooks));
  scenes.push(scene);
  rows.push(result.ok&&study.light>0?{...study,composition35:result.quality}:{reason:result.reason||'Нет света'});
 }
 if(rows.some(r=>!r.reason)){
  const {previous}=rankFacades(rows),i=rows.indexOf(previous);
  const options=variants(scenes[i],house.plan).slice(0,K-rows.length);
  for(const {name,fixed} of options){
   const p=bank.trials[i].program;
   const trial=bank.attempt(p,()=>refineTrial(house,p,fixed));
   trial.refinement={name,from:i+1,fixed};
  }
 }
 return bank.finish('b0');
}

function reuse(house,baseline,brief){
 const bank=budget(house,brief);
 for(const t of baseline.trials){
  const copy=bank.attempt(t.program,()=>t.result);
  if(t.refinement)copy.refinement=t.refinement;
  copy.replay=true;
 }
 return bank.finish('b0');
}
function execute(house,cache,bank,m){
 const batch=[];
 for(const program of m.programs){
  let replay=false;
  const trial=bank.attempt(program,()=>{
   const key=JSON.stringify(program);
   replay=cache.has(key);
   if(!replay)cache.set(key,compile(lib,house,program));
   return cache.get(key);
  });
  Object.assign(trial,{digit:m.digit,replay});
  batch.push(trial);
 }
 return batch;
}

const fixes={living:'осветлить гостиную',other:'добавить свет комнатам',street:'скрыть спальни',
 aligned:'выровнять окна',rhythm:'упростить ритм',proportions:'исправить пропорции',
 livingLux:'больше света',wide:'расширить окна',privateStreet:'скрыть окна',privateNeighbours:'уйти от соседа',
 simpleRoof:'упростить крышу',modernMaterial:'сменить покрытие',noColumns:'убрать колонны',
 pilasters:'добавить пилястры',cornice:'нужен карниз',classicMaterial:'нужен камень'};
function critique(digit,batch){
 const best=batch.filter(t=>t.result.ok).sort((a,b)=>Number(b.eligible)-Number(a.eligible)||b.score-a.score)[0];
 if(!best)return {digit,text:digit+' нет сборок, сменить схему окон'};
 const misses=Object.entries({...best.gates,...best.checks}).filter(([,v])=>!v);
 const next=misses.slice(0,1).map(([k])=>fixes[k]).join(', ')||'дать альтернативу';
 return {digit,text:digit+' '+Math.round(best.light)+' лк, видно '+best.privacy+'/201, '+next};
}

async function ask(context,feedback,count){
 const {house,brief,menu,infer}=context;
 const prompt=promptFor(house,brief.text,menu,feedback);
 const prediction=await infer(prompt);
 const digits=choose(prediction.logits,feedback.map(f=>f.digit),count);
 return {prompt,...prediction,digits};
}

async function agents(context,run){
 const {house,brief,menu}=context,once=budget(house,brief.id),loop=budget(house,brief.id);
 const first=await ask(context,[],3);
 for(const d of first.digits)run(once,menu[d-1]);
 const history=[],choices=[];
 const digit=first.digits[0];
 const batch=run(loop,menu[digit-1]);
 history.push(critique(digit,batch));
 const second=await ask(context,history,2);
 for(const d of second.digits)run(loop,menu[d-1]);
 choices.push({...first,digits:[digit]},second);
 return [{...once.finish('once'),choices:[first]},{...loop.finish('agent'),choices,history}];
}

export async function play(house,briefs,infer,notify=()=>{}){
 const menu=grammar(house),tasks=[],cache=new Map();
 const run=(bank,m)=>execute(house,cache,bank,m);
 const baseline=native(house,briefs[0].id);
 for(const brief of briefs){
  const random=budget(house,brief.id);
  for(const d of randomDigits(house))run(random,menu[d-1]);
  const b0=brief.id===baseline.brief?baseline:reuse(house,baseline,brief.id);
  tasks.push(b0,random.finish('random'),...await agents({house,brief,menu,infer},run));
  notify({id:house.id,brief:brief.id,unique:cache.size});
 }
 return {id:house.id,menu,tasks};
}

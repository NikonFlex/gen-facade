import {lib} from '../../gf88/scan.mjs';
import {compile} from '../engine/index.mjs';
import {budget} from '../search.mjs';
import {native,reuse} from './native.mjs';
import {critique} from './graph.mjs';
import {expand,patch,randomPrograms} from './dsl.mjs';
import {promptFor} from './prompt.mjs';

export function parseBatch(text,round){
 const key=round===1?'programs':'patches',n=round===1?9:3;
 try{
  const value=JSON.parse(text);
  if(!Array.isArray(value?.[key])||value[key].length!==n||Object.keys(value).length!==1)
   throw Error('Expected only '+key+' with '+n+' elements');
  return value[key].map(item=>({item}));
 }catch(error){return Array.from({length:n},()=>({parseError:error.message}))}
}
function parentSlots(bank){
 const {front,trials}=bank.finish('agent');
 const valid=trials.filter(t=>t.program);
 const tier=[valid.filter(t=>t.eligible),valid.filter(t=>t.result.ok),valid].find(a=>a.length)??[];
 const order=t=>front.includes(t.slot)?front.indexOf(t.slot):10;
 return tier.sort((a,b)=>order(a)-order(b)||b.score-a.score||a.slot-b.slot).map(t=>t.slot);
}
function revise(trials,item,parents){
 if(!parents.includes(item?.base)||Object.keys(item).length!==2)throw Error('Invalid patch base or keys');
 return patch(trials[item.base-1].dsl,item.changes);
}
function attempt(ctx,bank,entry,round,parents=null){
 const {house,cache}=ctx,{item,parseError}=entry;
 let replay=false,program=null,dsl=null;
 const trial=bank.attempt(null,()=>{
  try{
   if(parseError)throw Error(parseError);
   const p=parents?revise(bank.trials,item,parents):item;
   program=expand(house,p);dsl=p;
  }catch(error){
   const code=parseError?'JSON_INVALID':'DSL_REFUSAL';
   return {ok:false,reason:error.message,calls:0,diagnostics:[{code,direction:error.message}]};
  }
  const key=JSON.stringify(program);
  replay=cache.has(key);
  if(!replay)cache.set(key,compile(lib,house,program));
  return cache.get(key);
 });
 Object.assign(trial,{program,dsl,round,replay,parseError,patch:parents?item??null:null});
 trial.passport=critique(house,trial);
}
export async function branches(context){
 const {house,brief,infer}=context;
 const once=budget(house,brief.id),loop=budget(house,brief.id);
 const first=parseBatch(await infer(promptFor(context,[],[]),1),1);
 for(const entry of first.slice(0,3))attempt(context,loop,entry,1);
 for(const round of [2,3]){
  const parents=parentSlots(loop);
  const text=parents.length?await infer(promptFor(context,loop.trials,parents),round):'';
  for(const entry of parseBatch(text,round))attempt(context,loop,entry,round,parents);
 }
 for(const entry of first)attempt(context,once,entry,1);
 return [once.finish('once'),loop.finish('agent')];
}
export async function play(house,graph,briefs,ask){
 const tasks=[],cache=new Map(),input=randomPrograms(house,graph,86102);
 const baseline=native(house,briefs[0].id);
 for(const brief of briefs){
  const b0=brief.id===baseline.brief?baseline:reuse(house,baseline,brief.id);
  for(const t of b0.trials)Object.assign(t,{round:1,passport:critique(house,t)});
  const ctx={house,graph,brief,cache,infer:(prompt,n)=>ask(brief.id,n,prompt)};
  const random=budget(house,brief.id);
  for(const item of input)attempt(ctx,random,{item},1);
  tasks.push(b0,random.finish('random'),...await branches(ctx));
 }
 return {id:house.id,graph,tasks};
}

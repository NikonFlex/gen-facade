import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {readFileSync,writeFileSync,renameSync,existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {lib} from '../../gf88/scan.mjs';
import {budget} from '../search.mjs';
import {evaluate} from '../judge.mjs';
import {compile} from '../engine/index.mjs';
import {expand,patch} from '../v2/dsl.mjs';
import {critique} from '../v2/graph.mjs';
import {edits} from './actions.mjs';
import {intents} from './corpus.mjs';

const root='outputs/gf861-v3',topics=Object.keys(intents);
const read=name=>JSON.parse(readFileSync(name+'.json'));
const score=(s,k)=>s[k].utility;
export function choose(rank) {
 const best=[];
 const order=(a,b)=>score(rank,b)-score(rank,a)||a-b;
 for(let n=0;n<9;n++)best.push([n,n+9,n+18,n+27].sort(order)[0]);
 return best.sort(order);
}
function askModel(){
 const child=spawn('python3',['-u','-m','tools.hybrid.gf861.v3.infer'],{stdio:['pipe','pipe','inherit']});
 const replies=createInterface({input:child.stdout})[Symbol.asyncIterator]();
 return {close:()=>child.stdin.end(),infer:async req=>{
  child.stdin.write(JSON.stringify(req)+'\n');
  const response=await replies.next();
  if(response.done)throw Error('Model worker exited');
  return JSON.parse(response.value);
 }};
}
function measure(ctx,program,trace){
 const key=JSON.stringify(program),{cache,house}=ctx;
 trace.replay=cache.has(key);
 if(!trace.replay){
  const before=performance.now();
  const {svg,...result}=compile(lib,house,program);
  cache.set(key,{result,ms:performance.now()-before});
 }
 const {result,ms}=cache.get(key);
 trace.studioMs=ms;
 return result;
}
function attempt(ctx,bank,entry,round){
 const trace={...entry,round,program:null,dsl:null,replay:false,studioMs:0};
 const t=bank.attempt(null,()=>{
  try{
   const a=entry.patch;
   const dsl=a?patch(bank.trials[a.base-1].dsl,a.changes):entry.proposal;
   trace.program=expand(ctx.house,dsl);
   trace.dsl=dsl;
  }catch(e){
   return {ok:false,reason:e.message,calls:0,diagnostics:[{code:'DSL_REFUSAL',direction:e.message}]};
  }
  return measure(ctx,trace.program,trace);
 });
 delete trace.proposal;
 Object.assign(t,trace);
 t.passport=critique(ctx.house,t);
}
function visibleParents(house,trials,intent){
 // The model receives only flags for the predicted goal. No final judge data enter this view.
 const predicted=topics.find((_,i)=>intent[i])??'light';
 const valid=trials.filter(t=>t.dsl);
 const tier=[valid.filter(t=>t.eligible),valid.filter(t=>t.result.ok),valid].find(a=>a.length)??[];
 return tier.map(({slot,dsl,result})=>{
  const v=evaluate(house,predicted,result);
  return {slot,dsl,passport:critique(house,{slot,result,...v})};
 });
}
function editPool(g,parents,trials){
 const seen=new Set(trials.map(t=>JSON.stringify(t.dsl))),actions=[];
 for(const p of parents)for(const changes of edits(g,p.dsl)){
  const q={...p.dsl,...changes},key=JSON.stringify(q);
  if(seen.has(key))continue;
  seen.add(key);
  const axis=[q.composition,q.rhythm,q.profile,q.order,JSON.stringify(q.ops)].join('/');
  actions.push({base:p.slot,changes,axis});
 }
 return actions;
}
async function repair(ctx,bank,intent,round){
 const parents=visibleParents(ctx.house,bank.trials,intent);
 const actions=editPool(ctx.graph,parents,bank.trials);
 const response=actions.length>=3?await ctx.infer({graph:ctx.graph,intent,parents,actions}):
  {choices:[-1,-1,-1],ms:0,predictions:[]};
 for(const k of response.choices){
  const action=actions[k];
  const entry=action?{patch:{base:action.base,changes:action.changes},niche:bank.trials[action.base-1].niche}:
   {patch:null,niche:null};
  attempt(ctx,bank,entry,round);
 }
 return {...response,parents:parents.map(p=>p.slot),actions};
}
export async function runTask(ctx,method,init){
 const ranked=['b','full','oracle'].includes(method),loop=['c','full','oracle'].includes(method);
 const first=(ranked?choose(init.rank):Array.from({length:9},(_,i)=>i)).slice(0,loop?3:9);
 const bank=budget(ctx.house,ctx.brief.id),rounds=[];
 for(const index of first)attempt(ctx,bank,{proposal:init.dsls[index],patch:null,niche:index%9,index},1);
 if(loop)for(const r of [2,3])rounds.push(await repair(ctx,bank,init.intent,r));
 const times={intent:init.times.intent,policy:init.times.policy,rank:ranked?init.times.rank:0,
  patch:rounds.reduce((x,r)=>x+r.ms,0)};
 return {...bank.finish(method),times,intent:init.intent,first,patchLog:rounds};
}
async function runBrief(ctx,seed) {
 const {graph,brief,infer}=ctx;
 const init=await infer({graph,text:brief.text,seed});
 const oracle=await infer({graph,oracle:intents[brief.id],seed});
 const tasks=[];
 for(const m of ['a','b','c','full','oracle'])
  tasks.push(await runTask(ctx,m,m==='oracle'?oracle:init));
 return {tasks,record:{init,oracle,seed}};
}
export async function runHouse(house,graph,briefs,infer){
 const tasks=[],proposals={},cache=new Map();
 const seed=8610300+house.seed;
 for(const brief of briefs){
  const r=await runBrief({house,graph,brief,infer,cache},seed);
  proposals[brief.id]=r.record;
  tasks.push(...r.tasks);
 }
 return {id:house.id,graph,tasks,proposals};
}
async function main(){
 const smoke=process.argv[2]==='smoke',worker=Number(process.argv[2]??0),stride=Number(process.argv[3]??1);
 const panel=read(root+'/panel');
 const houses=smoke?read(root+'/mini').houses.slice(0,1):panel.houses;
 const graphs=smoke?{}:read('outputs/gf861-v2/graphs');
 const server=askModel();
 try{
  for(const [i,h] of houses.entries()){
   const out=root+(smoke?'/logs/smoke':'/raw/'+h.id)+'.json';
   if(!smoke&&(i%stride!==worker||existsSync(out)))continue;
   const graph=smoke?read(root+'/train/'+h.id).graph:graphs[h.id];
   const start=performance.now();
   const doc=await runHouse(h,graph,smoke?[{id:'light',text:'Светлая гостиная'}]:panel.briefs,server.infer);
   writeFileSync(out+'.tmp',JSON.stringify(doc));renameSync(out+'.tmp',out);
   console.log(new Date().toISOString(),h.id,doc.tasks.length,Math.round(performance.now()-start));
  }
 }finally{server.close()}
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)await main();

import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {expand,patch} from '../../v2/dsl.mjs';
import {evaluate,select} from '../../judge.mjs';
import {intents} from '../corpus.mjs';

const root='outputs/gf861-v3';
const read=f=>JSON.parse(readFileSync(root+'/'+f+'.json'));
const key=d=>JSON.stringify(d);
const methods=['a','b','c','full','oracle'];

export function verifyBatch(batch) {
 assert.equal(batch.dsls.length,36);
 assert.equal(batch.rank.length,36);
 assert.equal(new Set(batch.dsls.map(key)).size,36,'duplicate');
 assert.ok(batch.rank.every(r=>Number.isFinite(r.utility)));
}

export function verifyPatchRound(trials,log,limit) {
 const prev=trials.slice(0,limit).filter(t=>t.dsl);
 const tier=[prev.filter(t=>t.eligible),prev.filter(t=>t.result.ok),prev].find(a=>a.length)??[];
 assert.deepEqual(tier.map(t=>t.slot),log.parents);
 assert.equal(log.choices.length,3);
 for(const [i,index] of log.choices.entries()){
  const t=trials[limit+i];
  if(index<0){assert.equal(t.program,null);continue}
  const {base,changes}=log.actions[index];
  assert.ok(log.parents.includes(base));
  assert.deepEqual(t.patch,{base,changes});
  assert.deepEqual(t.dsl,{...trials[base-1].dsl,...changes});
  assert.notDeepEqual(t.dsl,trials[base-1].dsl);
 }
}
function sortedCandidates(batch) {
 const best=new Map();
 for(const [i,r] of batch.rank.entries()){
  const prev=best.get(i%9);
  if(prev===undefined||r.utility>batch.rank[prev].utility)best.set(i%9,i);
 }
 return [...best.values()].sort((a,b)=>batch.rank[b].utility-batch.rank[a].utility||a-b);
}
function verifyTask(h,t,batch){
 const kind=t.method,repair=['c','full','oracle'].includes(kind);
 const from=['a','c'].includes(kind)?Array.from({length:9},(_,i)=>i):sortedCandidates(batch);
 assert.deepEqual(t.first,from.slice(0,repair?3:9));
 assert.deepEqual(t.intent,batch.intent);
 assert.equal(t.trials.length,9);
 assert.equal(t.patchLog.length,repair?2:0);
 t.patchLog.forEach((log,j)=>verifyPatchRound(t.trials,log,3*(1+j)));
 for(const [i,r] of t.trials.entries()){
  assert.equal(r.slot,i+1);
  assert.equal(r.round,repair?1+Math.floor(i/3):1);
  if(r.round===1)assert.deepEqual(r.dsl,batch.dsls[t.first[i]]);
  if(r.dsl)assert.deepEqual(expand(h,r.dsl),r.program);
  const values=evaluate(h,t.brief,r.result);
  for(const [k,v] of Object.entries(values))assert.deepEqual(r[k],v);
 }
 const {front,portfolio}=select(h,t.brief,t.trials);
 assert.deepEqual(t.front,front);
 assert.deepEqual(t.portfolio,portfolio);
}
function record(t,stats){
 const s=stats[t.method];
 s.byBrief[t.brief]+=Number(t.trials.some(x=>x.full));
 for(const n of [3,6,9])s.growth[n]+=Number(t.trials.slice(0,n).some(x=>x.full));
 for(const r of t.trials){
  const reason=r.result.reason??'';
  if(!r.result.ok)s.failures[reason]=(s.failures[reason]??0)+1;
  for(const op of r.dsl?.ops??[])s.ops[op.op]++;
  if(!r.patch)continue;
  const parent=t.trials[r.patch.base-1];
  if(r.full&&!parent.full)s.gain++;
  if(!r.full&&parent.full)s.loss++;
 }
}
function verifyHouse(h,stats){
 const doc=read('raw/'+h.id);
 const cache=new Set();
 for(const [b,{init,oracle}] of Object.entries(doc.proposals)){
  for(const batch of [init,oracle]){
   verifyBatch(batch);
   for(const p of batch.dsls)expand(h,p);
   stats.candidates+=36;
  }
  assert.deepEqual(oracle.intent,intents[b]);
  const tasks=doc.tasks.filter(t=>t.brief===b);
  assert.deepEqual(tasks.map(t=>t.method),methods);
  if(key(init.intent)===key(oracle.intent)){
   assert.deepEqual(init.dsls,oracle.dsls);
   const compact=t=>t.trials.map(r=>[r.dsl,r.result.hash,r.score,r.eligible]);
   assert.deepEqual(compact(tasks[3]),compact(tasks[4]));
   stats.matched++;
  }
  for(const t of tasks){
   verifyTask(h,t,t.method==='oracle'?oracle:init);
   for(const r of t.trials)if(r.program){
    const tag=key(r.program);
    assert.equal(r.replay,cache.has(tag));
    cache.add(tag);
   }
   record(t,stats);
  }
 }
}
function training(){
 let rows=0,pairs=0;
 for(const h of read('mini').houses){
  const data=read('train/'+h.id);
  for(const [i,row] of data.rows.entries()){
   assert.deepEqual(row.intent,intents[row.topic]);
   assert.ok([1,2].includes(row.calls));
   expand(h,row.dsl);
   rows++;
   if(row.parent===null)continue;
   assert.ok(row.parent<i);
   assert.deepEqual(row.dsl,patch(data.rows[row.parent].dsl,row.changes));
   pairs++;
  }
 }
 return {rows,pairs};
}
function main(){
 const stats={candidates:0,matched:0,training:training()};
 for(const method of methods)stats[method]={failures:{},byBrief:{light:0,private:0,modern:0,classic:0},
  gain:0,loss:0,ops:{shift:0,split:0,remove:0},growth:{3:0,6:0,9:0}};
 for(const h of read('panel').houses)verifyHouse(h,stats);
 writeFileSync(root+'/audit.json',JSON.stringify(stats,null,2));
 console.log(stats.candidates,stats.matched,stats.training);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();

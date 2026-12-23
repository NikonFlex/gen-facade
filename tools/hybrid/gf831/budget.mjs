import {root,panel,read,save,oldDoc,menu,enrich,prior,category} from './base.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';

// Reporting can retain several constraints. The frozen policy uses one cause per attempt.
export function causeGroups(causes){
 if(!causes.length)return ['empty'];
 return [...new Set(causes.flatMap(reason=>reason.split('; ')).map(reason=>
  /Отступ от угла|Слишком узкий простенок/.test(reason)?'geometry':category(reason)))];
}

export function count(old,seq,next,order){
 const attempts={old:Math.min(2,seq.length),old4:seq.length};
 assert(seq.length<=4&&new Set(seq).size===seq.length);
 assert(seq.every((i,k)=>old[i]&&(!old[i].ok||k===seq.length-1)));
 const accepted=seq.slice(0,2).some(i=>old[i].ok);
 for(const key of ['rule','net']){
  const indices=order[key];
  assert.deepEqual([...indices].sort((a,b)=>a-b),next.map((_,i)=>i));
  attempts[key]=attempts.old;
  if(!accepted)for(const i of indices.slice(0,2)){
   attempts[key]++;
   if(next[i].ok)break;
  }
 }
 const all=[...old,...next];
 const causes=[...new Set(all.filter(r=>!r.ok).map(r=>r.reason))];
 return {attempts,noSolution:!all.some(r=>r.ok),causes};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const orders=read(root+'order.json'),totals={};
 const houses={},unresolved={},causes={},gains=[],unassisted=[],optional={};
 const results=read(root+'results.json');
 let maxLoss=0;
 for(const item of panel()){
  const {id}=item,old=oldDoc(id),next=read(root+'test/'+id+'.json');
  assert.deepEqual(old.base,next.base);
  const indices=prior(enrich(item,menu(item)).rows,old.rows,4);
  const row=count(old.rows,indices,next.rows,orders[id]);
  houses[id]=row;
  for(const [k,n] of Object.entries(row.attempts))totals[k]=(totals[k]??0)+n;
  const ok=[...old.rows,...next.rows].filter(r=>r.ok);
  for(const r of ok)maxLoss=Math.max(maxLoss,r.loss,r.shadow,r.third);
  if(ok.length&&!old.rows.some(r=>r.ok))gains.push(id);
  if(ok.some(r=>!r.extra&&!r.shifts?.some(Boolean)&&!r.sills?.some(Boolean)))unassisted.push(id);
  if(row.noSolution){
   const flags=causeGroups(row.causes);
   for(const flag of flags)(causes[flag]??=[]).push(id);
   unresolved[id]={old:old.blocked,next:next.blocked,reasons:row.causes};
  }
  for(const key of ['old','old4']){
   const rule=results.methods.rule.fullIds.includes(id);
   const other=results.methods[key].fullIds.includes(id);
   const pair=optional[key]??={wins:[],losses:[],ties:0};
   if(rule===other)pair.ties++;
   else (rule?pair.wins:pair.losses).push(id);
  }
 }
 assert(Number.isFinite(maxLoss)&&maxLoss<=1e-6);
 assert.equal(Object.keys(houses).length-Object.keys(unresolved).length,results.possible);
 assert.equal(gains.length,results.possible-results.oldPossible);
 save(root+'budget.json',{totals,maxLoss,gains,unassisted,ruleVs:optional,causes,unresolved,houses});
}

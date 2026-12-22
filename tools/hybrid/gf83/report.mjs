import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {catalog21} from '../fresh/synth/registry21.mjs';
import {save} from '../gf82/run.mjs';
import {best,methods,rank,read,root} from './run.mjs';

export function summarize(houses) {
 for (const h of houses) {
  assert.deepEqual(h.picks,rank(h.trials));
  for (const t of h.trials) {
   if (t.ok) assert.ok(Number.isFinite(t.s)&&Number.isFinite(t.a));
   else assert.ok(t.reason && t.issues.length);
  }
 }
 return Object.fromEntries(methods.map((k,i)=>{
  const choices=houses.map(h=>h.trials[h.picks[k]]);
  const mean=key=>choices.reduce((a,t)=>a+t[key],0)/choices.length;
  return [k,{n:houses.length,s:mean('s'),a:mean('a'),
   full:choices.filter(t=>t.s===100).length,
   fullClean:choices.filter(t=>t.s===100&&t.a===100).length,
   weak:choices.filter(t=>t.facts?.wood&&!t.facts.contrast).length,
   changes:i?houses.filter(h=>h.picks[k]!==h.picks[methods[i-1]]).map(h=>h.id):[]}];
 }));
}

export function trajectory(trials,steps) {
 assert.equal(steps.length,4);
 const indices=[0],used=new Set();
 return steps.map(({action,trial})=>{
  assert.ok(Number.isInteger(action)&&action>=1&&action<=6&&!used.has(action));
  assert.ok(Number.isInteger(trial)&&trials[trial]&&!trials[trial].paint&&!indices.includes(trial));
  indices.push(trial);
  used.add(action);
  const index=best(trials,indices);
  const {s,a}=trials[index];
  return {action,trial,index,s,a};
 });
}

// Separate post-hoc replay. The decision to reserve the last slot sees only the prefix.
export function reserve(h,steps,woodTrial) {
 const prefix=steps.slice(0,3);
 const winner=best(h.trials,[0,...prefix.map(s=>s.trial)]);
 if (h.trials[winner].s>0 || prefix.some(step=>step.action===3)) return trajectory(h.trials,steps);
 return trajectory(h.trials,[...prefix,{action:3,trial:woodTrial}]);
}

const details=new Map(catalog21.map(([id,,,label])=>[id,label]));
export function describeEvidence({lost,note}) {
 const reason=note.startsWith('Исключение для applied')
  ? 'Замена фронтонных деталей предусмотрена только для перехода с двускатной крыши на вальмовую.'
  : note;
 if (!lost.length) return reason;
 return reason+' Утрачены детали — '+lost.map(id=>details.get(id)??id).join(', ')+'.';
}

export function singleEntry(h,keepBelt) {
 const finish=h.project.input.finish;
 const label=keepBelt&&finish==='base'?'Вставка с сохранением пояса':
  finish==='entry'?'Дерево как второе покрытие':'Привязка дерева ко входу';
 return h.trials.findIndex(t=>t.label===label);
}

function diagnoseReserve(houses) {
 const independent=[],replays={};
 for (const h of houses) {
  const trial=singleEntry(h,false);
  const preserved=singleEntry(h,true);
  assert.ok(trial>0&&preserved>0);
  const t=h.trials[trial],p=h.trials[preserved];
  independent.push({id:h.id,trial,s:t.s,a:t.a,belt:t.facts?.belt,
   preserved:{trial:preserved,s:p.s,a:p.a,belt:p.facts?.belt}});
  if (!h.agents) continue;
  const tool=h.agents.rules.find(r=>r.action===3);
  assert.equal(tool.trial,trial);
  replays[h.id]=Object.fromEntries(['solo','team'].map(k=>[k,reserve(h,h.agents[k],trial)]));
 }
 return {independent,replays};
}

function ledger(houses) {
 const rows=[['house','trial','label','ok','S','A','oldReason','reason','exception','paths','missing','before','after','lost','fields','selected','hash','note']];
 for (const h of houses) h.trials.forEach((t,i)=>{
  const f=t.evidence.flow;
  rows.push([h.id,i,t.label,t.ok,t.s,t.a,t.strictReason,t.reason,t.exception,
   f&&JSON.stringify(f.paths),f?.missingWalls,h.trials[0].signals.outlets,f?.outlets??t.signals?.outlets,
   t.evidence.lost,t.fields,methods.filter(m=>h.picks[m]===i),t.hash,t.evidence.note]);
 });
 return rows.map(row=>row.map(x=>String(x??'').replace(/[\r\n\t]/g,' ')||'-').join('\t')).join('\n')+'\n';
}

function main() {
 const ids=Array.from({length:60},(_,i)=>(i<48?'471':'481')+'-h'+String(i%48+1).padStart(2,'0'));
 const audit=readFileSync(root+'/local-audit.jsonl','utf8').trim().split('\n').map(line=>JSON.parse(line));
 assert.deepEqual(audit.map(r=>r.id).sort(),ids);
 assert.ok(audit.every(r=>r.ok===true&&r.selected===4&&r.replayed>0));
 const {traces,timings}=read(root+'/agents.json');
 assert.deepEqual(Object.keys(traces).sort(),['471-h07','471-h14','481-h05']);
 const previous=read('outputs/gf82/web/data.json').houses;
 const agents={};
 const houses=ids.map(id=>{
  const h=read(root+'/local/'+id+'.json');
  assert.equal(h.id,id);
  const old=previous.find(p=>p.id===id).jobs.find(j=>j.id==='roof');
  for (const t of h.trials) {
   t.evidence.note=describeEvidence(t.evidence);
   if (t.reason!=='drain-uncovered') continue;
   const source=old.trials.find(o=>o.label===t.label&&o.reason===t.reason);
   const detail=source?.issues.find(issue=>issue.id===t.reason);
   if (detail) t.evidence.note=detail.why;
  }
  if (traces[id]) {
   h.agents={};
   agents[id]={};
   for (const mode of ['solo','team','rules']) {
    const steps=traces[id][mode];
    agents[id][mode]=trajectory(h.trials,steps);
    h.agents[mode]=steps.map(({role,label,action,trial,feedback})=>({role,label,action,trial,feedback}));
   }
  }
  return h;
 });
 const summary=summarize(houses);
 const web=root+'/web';
 mkdirSync(web,{recursive:true});
 save(root+'/results.json',{summary,agents,timings,postHoc:diagnoseReserve(houses),replayed:audit.reduce((s,r)=>s+r.replayed,0)});
 writeFileSync(web+'/trials.tsv',ledger(houses));
 save(web+'/data.json',{summary,houses});
 console.log(summary);
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href) main();

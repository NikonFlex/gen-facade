import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {choose} from '../grammar.mjs';

const root='outputs/gf861/';
const read=f=>JSON.parse(readFileSync(root+f));
const recommendation=t=>t.portfolio.length ? t.trials[t.portfolio[0]-1].result.hash : null;
const increment=(bank,k)=>{bank[k]=(bank[k]??0)+1};

export function diagnoseChoice(once,loop,pair){
 const [first,second]=pair;
 const top=choose(first.logits,[],3),initial=top.slice(0,1);
 const next=choose(second.logits,initial,2);
 assert.deepEqual(once.choices,[{...first,digits:top}]);
 assert.deepEqual(loop.choices,[{...first,digits:initial},{...second,digits:next}]);
 return {
  firstDigit:top[0],
  changedSet:next.some(d=>!top.includes(d)),
  changedRecommendation:recommendation(once)!==recommendation(loop),
 };
}

function countTrial(stats,t){
 if(t.program.style)stats.styles.add(t.program.style.id);
 for(const op of t.program.ops)increment(stats.operations,op.op);
 if(!t.result.ok){
  increment(stats.refused,t.result.diagnostics[0].code);
  return;
 }
 for(const code of t.result.applied)stats.details.add(code);
 for(const [name,pass] of Object.entries(t.gates))if(!pass)increment(stats.failedGates,name);
 if(t.eligible)for(const code of t.result.applied)stats.admittedDetails.add(code);
}
const newStats=()=>({refused:{},failedGates:{},operations:{},styles:new Set(),details:new Set(),admittedDetails:new Set()});

function audit(panel,summary){
 const stats={},firstDigits={},programStyles=new Set();
 let changedSet=0,changedRecommendation=0,firstConstant=0,requests=0;
 for(const house of panel.houses){
  const bytes=readFileSync(root+'raw/'+house.id+'.json');
  assert.equal(createHash('sha256').update(bytes).digest('hex'),summary.sha256[house.id]);
  const {menu,tasks}=JSON.parse(bytes);
  for(const m of menu)for(const p of m.programs)programStyles.add(p.style.id);
  const initial=new Set();
  let n=0;
  for(const {id} of panel.briefs){
   const record=()=>read('predictions/'+house.id+'-'+String(++n).padStart(2,'0')+'.json');
   const row=Object.fromEntries(tasks.filter(t=>t.brief===id).map(t=>[t.method,t]));
   const result=diagnoseChoice(row.once,row.agent,[record(),record()]);
   requests+=2;
   initial.add(result.firstDigit);
   increment(firstDigits,result.firstDigit);
   changedSet+=Number(result.changedSet);
   changedRecommendation+=Number(result.changedRecommendation);
   for(const [method,task] of Object.entries(row)){
    const metric=stats[method]??=newStats();
    for(const trial of task.trials)countTrial(metric,trial);
   }
  }
  firstConstant+=Number(initial.size===1);
 }
 return {requests,firstDigits,firstConstant,changedSet,changedRecommendation,programStyles,stats};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const doc=audit(read('panel.json'),read('summary.json'));
 const list=(_,v)=>v instanceof Set?[...v].sort((a,b)=>a-b):v;
 console.log(JSON.stringify(doc,list,2));
}

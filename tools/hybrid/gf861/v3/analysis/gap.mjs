// Exploratory decomposition of missing portfolio alternatives. No simulator calls.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {windowChange,plasticChange} from '../../judge.mjs';

export function gap(house,{trials,portfolio}){
 const best=trials[portfolio[0]-1];
 const eligible=trials.filter(t=>t.eligible);
 if(!eligible.length)return 'empty';
 assert.ok(best?.eligible);
 if(eligible.length===1)return 'only';
 const w=eligible.filter(t=>windowChange(house,best,t));
 const p=eligible.filter(t=>plasticChange(best,t));
 const pair=w.some(t=>p.includes(t));
 assert.equal(pair,portfolio.length>=2);
 if(pair)return 'pair';
 if(!w.length)return p.length?'windows':'both';
 return p.length?'separate':'plastic';
}

function main(){
 const root='outputs/gf861-v3/';
 const read=name=>JSON.parse(readFileSync(root+name+'.json'));
 const counts={},losses=[];
 for(const h of read('panel').houses){
  const {tasks}=read('raw/'+h.id);
  for(const t of tasks){
   const reason=gap(h,t);
   const bucket=counts[t.method]??={};
   bucket[reason]=(bucket[reason]??0)+1;
   if(t.method!=='full')continue;
   const b=tasks.find(s=>s.method==='b'&&s.brief===t.brief);
   assert.deepEqual(t.trials.slice(0,3).map(x=>x.dsl),b.trials.slice(0,3).map(x=>x.dsl));
   if(reason!=='pair'&&b.portfolio.length>=2)losses.push([h.id,t.brief,reason]);
  }
 }
 writeFileSync(root+'gap.json',JSON.stringify({counts,losses},null,2));
 console.log(counts,losses);
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)main();

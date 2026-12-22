import assert from 'node:assert/strict';
import {existsSync,readFileSync,writeFileSync} from 'node:fs';
import {save} from '../gf82/run.mjs';
import {read} from '../gf88/scan.mjs';
import {detail} from '../gf816/limits.mjs';
import {limits} from './audit.mjs';
import {root} from './control.mjs';

const jobs=read(root+'jobs.json'),report=read(root+'results.json'),vision=read(root+'vision.json');
assert.equal(jobs.length,144);
const houses={};
function action(doc,a,reason){
   const changes=doc.nodes.flatMap(n=>{
    const v=a.x.coords[n.wall][n.index];
    const delta=[n.u,n.b,n.t,n.width].map((x,k)=>+((v[k]-x)*100).toFixed(3));
    return delta.some(Boolean)?[{w:n.wall,i:n.index,delta,floor:n.floor,room:n.room}]:[];
   });
   return {changes,reason,lux:a.result.lux,garden:a.result.garden,outside:a.outside};
}

function summarize(mode){
 const rows=[],reasons={};
 let checked=0,proposed=0,allowed=0,shifted=0,linked=0,controls=0;
 for(let i=1;i<=48;i++){
  const id=(mode==='test'?'551':'541')+'-h'+String(i).padStart(2,'0');
  const doc=read(root+mode+'/'+id+'.json'),audit=read(root+'audit/'+id+'.json');
  assert(doc.id===id&&audit.id===id&&audit.rows.length===3);
  assert.equal(doc.actions.length,audit.trials.length);
  const frames=audit.codes.length||mode==='test'?read(root+'images/'+id+'.json'):null;
  checked+=audit.codes.length;
  rows.push(...audit.rows);
  const actions={0:{changes:[],reason:'',lux:doc.base.lux,garden:doc.base.garden,outside:[]}};
  controls+=doc.priorCount;
  for(const a of doc.actions){
   const reason=detail(a.result);
   if(a.code>=2000){
    proposed++;
    if(a.result.ok){
     allowed++;
     if(a.x.shift>1e-7)shifted++;
    }else reasons[a.result.reason]=(reasons[a.result.reason]??0)+1;
   }
   actions[a.code]=action(doc,a,reason);
  }
  if(mode!=='test')continue;
  const selected=jobs.filter(j=>j.id===id);
  const picks=new Set(selected.flatMap(j=>Object.values(j.methods).map(r=>r.pick)).filter(Boolean));
  assert.deepEqual(picks,new Set(audit.codes));
  for(const code of picks)if(code>=2000&&frames.parts[code].length)linked++;
  const predictions=vision.rows.filter(t=>t.id===id);
  for(const code of new Set(selected.map(j=>j.methods.graph.pick))){
   for(const w of new Set(actions[code].changes.map(c=>c.w))){
    assert.equal(predictions.filter(t=>t.code===code&&t.wall===w).length,
     4*doc.nodes.filter(n=>n.wall===w).length);
   }
  }
  houses[id]={frames,actions,base:doc.base,limits:audit.rows,predictions,
   wall:doc.nodes.find(o=>o.use==='living').wall};
 }
 const full=key=>rows.filter(r=>r[key].s===100).length;
 return {controls,proposed,allowed,shifted,checked,reasons,old:full('old'),fixed:full('fixed'),full:full('best'),
  improved:rows.filter(r=>r.old.s<r.best.s).length,unresolved:rows.filter(r=>r.best.s<100),
  axisWins:rows.filter(r=>r.fixed.s<100&&r.best.s===100),...(mode==='test'?{linked}:{})};
}

const diagnostic=summarize('diagnosis'),test=summarize('test');
assert.equal(test.full,report.stats.ceiling.full);
assert.equal(test.old,report.stats.exhaustive.full);
save(root+'summary.json',{diagnostic,test,vision:vision.report});
const html=readFileSync(new URL('./page.html',import.meta.url),'utf8');
assert.equal(html.split('/*DATA*/').length,2);
function write(name,data){
 for(const j of data.jobs){
  const h=data.houses[j.id];
  for(const {pick} of Object.values(j.methods)){
   const a=h.actions[pick];
   assert(!a.reason);
   for(const c of a.changes)assert(h.frames.shots[pick][c.w]);
  }
 }
 writeFileSync(root+name,html.replace('/*DATA*/',()=>JSON.stringify(data).replaceAll('<','\\u003c')));
}
const screen=read(root+'screened.json'),split=read(root+'split.json'),more=read(root+'more-vision.json');
for(const [i,j] of jobs.entries()){
 const s=screen.jobs[i],b=split.jobs[i];
 for(const ref of [s,b])assert(j.id===ref.id&&j.target===ref.target);
 Object.assign(j.methods,s.methods,{split:b.run});
}
for(const {id,reasons} of read(root+'trim.json').data){
 const h=houses[id],file=root+'followup/'+id+'.json';
 h.reasons=reasons;
 if(existsSync(file)){
  const extra=read(file);
  for(const k of Object.keys(extra))Object.assign(h.frames[k],extra[k]);
 }
 h.predictions.push(...more.rows.filter(t=>t.id===id&&!h.predictions.some(v=>v.code===t.code)));
}
write('index.html',{jobs,stats:{...report.stats,...screen.stats,split:split.stats},houses,
 full:test.full,fixed:test.fixed,confirm:false});

const confirm=read(root+'confirm/report.json');
const other={};
for(const id of new Set(confirm.jobs.map(j=>j.id))){
 const doc=read(root+'confirm/rows/'+id+'.json');
 const frames=read(root+'confirm/verified/'+id+'.json');
 const actions={0:{changes:[],reason:'',lux:doc.base.lux,garden:doc.base.garden,outside:[]}};
 for(const a of doc.actions)actions[a.code]=action(doc,a,doc.reasons[a.code]||detail(a.result));
 other[id]={frames,actions,base:doc.base,limits:limits(doc),reasons:doc.reasons,
  predictions:[],wall:doc.nodes.find(o=>o.use==='living').wall};
}
assert.equal(Object.keys(other).length,24);
const rows=Object.values(other).flatMap(h=>h.limits);
write('confirm.html',{jobs:confirm.jobs,stats:confirm.stats,houses:other,confirm:true,
 full:rows.filter(r=>r.best.s===100).length,fixed:rows.filter(r=>r.fixed.s===100).length});

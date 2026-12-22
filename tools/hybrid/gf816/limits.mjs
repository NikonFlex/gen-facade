import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {catalog21} from '../fresh/synth/registry21.mjs';
import {save} from '../gf82/run.mjs';
import {recommendations} from '../gf85/quality.mjs';
import {read} from '../gf88/scan.mjs';
import {root} from './scan.mjs';

const names=new Map(catalog21.map(([k,,,name])=>[k,name]));
const change={added:'Новая деталь',lost:'Исчезает деталь',shutter:'Ставни близко к углу'};
const rules=['углы','простенки','пропорции','водосток','пояс','контраст',...recommendations.map(r=>r[0])];

export function detail(r){
 if(r.ok)return '';
 assert(r.reason?.length);
 if(r.reason==='декор'){
  assert(r.flags.length);
  return [...new Set(r.flags.map(f=>{
   assert(names.has(f.id)&&change[f.kind]);
   return change[f.kind]+' «'+names.get(f.id)+'», стена '+f.wall;
  }))].join('. ');
 }
 if(r.lost)return 'Новые замечания — '+r.lost.map(k=>rules[k]).join(', ');
 const reason=r.reason.replaceAll('applied','пропала исходная деталь').replaceAll('outlets','меньше выпусков водостока').replaceAll('; ',', ');
 const short=(r.notes??[]).map(n=>'стена '+n.wall+', этаж '+n.floor+', не хватает '+Number(n.shortCm.toFixed(2))+' см');
 return [reason,...short].join(' · ');
}

export function optimum(doc,target,limit){
 const list=[{code:0,result:doc.base},...doc.actions.slice(0,limit)];
 let best;
 for(const {code,result:r} of list){
  if(code&&!r.ok)continue;
  const gain=100*(r.lux/doc.base.lux-1);
  const s=+(30*Number(r.garden)+70*Math.max(0,Math.min(1,gain/target))).toFixed(7);
  const a=r.a;
  if(!best||s>best.s||s===best.s&&a>best.a)best={pick:code,s,a,lux:r.lux,gain,garden:r.garden};
 }
 return best;
}

export function explain(doc,target){
 const old=optimum(doc,target,doc.oldCount),best=optimum(doc,target,doc.actions.length);
 const shortLux=Math.max(0,+(doc.base.lux*(1+target/100)-best.lux).toFixed(6));
 const refused=doc.actions.filter(x=>!x.result.ok).map(a=>({code:a.code,reason:detail(a.result)}));
 return {id:doc.id,target,old,best,full:best.s===100,shortLux,refused};
}

export function limits(folder){
 const test=folder==='test';
 const previous=read(test?root+'jobs.json':'outputs/gf815/jobs.json');
 const docs=new Map();
 const cases=previous.map(j=>{
  if(!docs.has(j.id))docs.set(j.id,read(root+folder+'/'+j.id+'.json'));
  const d=docs.get(j.id);
  const result=explain(d,j.target);
  const verify=(r,method)=>{
   for(const k of ['pick','s','a'])assert.equal(r[k],j.methods[method][k]);
  };
  verify(result.old,test?'exhaustive':'ceiling');
  if(test)verify(result.best,'ceiling');
  return result;
 });
 assert.equal(cases.length,144);
 const deficits=cases.filter(x=>x.old.s<100);
 if(!test)assert.equal(deficits.length,55);
 const full=cases.filter(r=>r.full).length;
 const summary={old:cases.length-deficits.length,full,recovered:deficits.filter(x=>x.full).length,
  better:deficits.filter(x=>x.best.s>x.old.s).length,
  blocked:deficits.filter(x=>!x.full).length,
  oldOnlyGarden:deficits.filter(x=>x.old.gain<=0).length,
  onlyGarden:cases.filter(x=>x.best.gain<=0).length};
 const houses=Array.from(docs.values(),d=>({id:d.id,base:d.base.lux,old:d.oldCount,count:d.actions.length,
  screened:d.blocked,notSelected:d.remaining,
  trials:d.actions.map(a=>({code:a.code,reason:detail(a.result),lux:a.result.lux}))}));
 return {summary,houses,deficits};
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const folder=process.argv[2];
 assert(['test','diagnosis'].includes(folder));
 const data=limits(folder);
 save(root+folder+'-limits.json',data);
 console.log(data.summary);
}

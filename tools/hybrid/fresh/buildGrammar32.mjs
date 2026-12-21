import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync,copyFileSync} from 'node:fs';
import {generate,elevation21} from './synth/core.mjs';
import {check31} from './synth/check31.mjs';
import {profiles21} from './synth/styles21.mjs';
import {houseGrammar,controls,thresholds} from './grammar32.mjs';

const [site,root]=process.argv.slice(2);
if(!root)throw Error('node tools/hybrid/fresh/buildGrammar32.mjs SITE31 ROOT');
const read=f=>JSON.parse(readFileSync(f));
const write=(name,v)=>writeFileSync(root+'/'+name,JSON.stringify(v,null,2)+'\n');
const lib=read(site+'/catalog.json');
const main=thresholds.indexOf(.5);
const fields=['grouped','doubles','contrast','entryGrouped','otherGrouped','entryContrast',
 'otherContrast','windows','pier','step','relative','aspect','axis','groupAxis'];
const methods=['regular','paired'];
const mean=xs=>xs.length?xs.reduce((a,b)=>a+b)/xs.length:null;
const change=(p,index=main)=>p.paired.metrics[index].grouped-p.regular.metrics[index].grouped;
const sign=x=>Math.abs(x)<=1e-9?0:Math.sign(x);

function summarize(pairs,key,index){
 const valid=pairs.map(p=>methods.map(m=>p[m].metrics[index][key])).filter(xs=>xs.every(Number.isFinite));
 const diffs=valid.map(([a,b])=>b-a);
 const count=direction=>diffs.filter(d=>sign(d)===direction).length;
 return {n:valid.length,regular:mean(valid.map(v=>v[0])),paired:mean(valid.map(v=>v[1])),
  delta:mean(diffs),more:count(1),same:count(0),less:count(-1)};
}

function auditedPairs(style){
 const pairs=read(root+'/pairs/'+style+'.json');
 const {pool}=read(site+'/pools/free-'+style+'.json');
 assert.deepEqual(pairs.map(p=>[p.style,p.id,p.original]),pool.map(r=>[style,r.id,r.project.input.rhythm]));
 for(const p of pairs)for(const m of methods){
  if(p[m].refusal)continue;
  assert.equal(p[m].metrics.length,thresholds.length);
  for(const entry of p[m].metrics){
   for(const k of fields)assert.ok(Number.isFinite(entry[k])||entry[k]===null);
   assert.ok(Number.isFinite(entry.grouped)&&entry.windows>0);
  }
 }
 return pairs;
}

function status(rows){
 const regular=rows.filter(p=>p.regular.refusal).length;
 const paired=rows.filter(p=>p.paired.refusal).length;
 const both=rows.filter(p=>p.regular.refusal&&p.paired.refusal).length;
 return {total:rows.length,regular,paired,both,complete:rows.length-regular-paired+both};
}

function exportCSV(rows){
 const header=['profile','attempt','original','sameLayout',...methods.flatMap(m=>[m+'-refusal',...fields.map(k=>m+'-'+k)])];
 const data=rows.map(p=>[p.style,p.id,p.original,p.regular.layout&&p.paired.layout?unchanged(p):null,...methods.flatMap(m=>[
  '"'+(p[m].refusal??'').replaceAll('"','""')+'"',...fields.map(k=>p[m].metrics?.[main][k]??'')])]);
 writeFileSync(root+'/houses.csv',[header,...data].map(line=>line.join(',')).join('\n')+'\n');
}

function examples(pairs){
 return [1,0,-1].map(s=>pairs.find(p=>sign(change(p))===s)).filter(Boolean);
}

function render(p){
 const profile=profiles21.find(v=>v.id===p.style);
 const row=read(site+'/pools/free-'+p.style+'.json').pool.find(r=>r.id===p.id);
 const demo={style:p.style,label:profile.label,attempt:p.id,delta:change(p)};
 for(const rhythm of methods){
  const h=generate(lib,{...structuredClone(row.project.input),rhythm});
  assert.equal(check31(h).signature,row.signature);
  const {rows,...metrics}=houseGrammar(h,.5,true);
  assert.deepEqual(metrics,p[rhythm].metrics[main]);
  const walls=h.walls.map(w=>{
   const name=[p.style,p.id,rhythm,w.index].join('-')+'.svg';
   const svg=elevation21(h,w);
   writeFileSync(root+'/site/'+name,svg);
   const viewBox=svg.match(/viewBox="([^"]+)"/)[1];
   return {name,viewBox,length:w.length,rows:rows.filter(r=>r.wall===w.index)};
  });
  demo[rhythm]={metrics,walls};
 }
 return demo;
}

const rows=profiles21.flatMap(p=>auditedPairs(p.id)).sort((a,b)=>a.style-b.style||a.id-b.id);
assert.equal(rows.length,1778);
const complete=rows.filter(p=>!p.regular.refusal&&!p.paired.refusal);
const unchanged=p=>p.regular.layout===p.paired.layout;
assert.ok(complete.every(p=>methods.every(m=>/^[a-f0-9]{64}$/.test(p[m].layout))));
const layout={same:complete.filter(unchanged).length,
 changedAtTie:complete.filter(p=>sign(change(p))===0&&!unchanged(p)).length};
const baseline=Object.fromEntries(fields.map(k=>[k,summarize(complete,k,main)]));
const original=Object.fromEntries([...new Set(rows.map(r=>r.original))].map(k=>[k,status(rows.filter(p=>p.original===k))]));
const profiles=profiles21.map(({id})=>({style:id,...summarize(complete.filter(p=>p.style===id),'grouped',main)}));
const sensitivity=thresholds.map((t,i)=>({t,grouped:summarize(complete,'grouped',i),doubles:summarize(complete,'doubles',i)}));
const source=read('docs/hybrid/gf32/grammar-controls.json');
const historical=thresholds.map(t=>({t,...controls(source,t)}));
mkdirSync(root+'/site',{recursive:true});
const demo=examples(complete).map(render);
write('report.json',{status:status(rows),layout,original,baseline,sensitivity,profiles,
 examples:demo.map(({style,attempt,delta})=>({style,attempt,delta})),historical});
exportCSV(rows);
copyFileSync(root+'/houses.csv',root+'/site/houses.csv');
write('site/data.json',{demo,status:status(rows),layout,baseline,sensitivity,profiles});
copyFileSync(new URL('./grammar32.html',import.meta.url),root+'/site/index.html');

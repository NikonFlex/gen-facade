import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
import {better} from './select.mjs';
import {applyPatch} from '../gf8/gallery/patch.mjs';

export const root='outputs/gf87/';
export const read=file=>JSON.parse(readFileSync(root+file+'.json'));
const eps=1e-6;
const openingChecks=[0,1,2,6,7,8];

export function locked(job,row) {
 // On pitched roofs a window move can relocate a downpipe.
 const fixed=job==='garden'?[]:[...openingChecks];
 if(job==='color'||job==='garden'&&row.facts.roof==='flat')fixed.push(3);
 return fixed.filter(i=>row.rules[i].pass===false);
}

function stats(data,key) {
 const rows=data.map(x=>x[key]);
 const mean=k=>rows.reduce((n,x)=>n+x[k],0)/rows.length;
 const failures=rows[0].rules.map(({label},i)=>[label,rows.filter(x=>x.rules[i].pass===false).length]);
 return {s:mean('s'),a:mean('a'),full:rows.filter(x=>x.s>=100-eps).length,
  both:rows.filter(x=>x.s>=100-eps&&x.a>=100-eps).length,
  improved:data.filter(x=>x[key].a>x.start.a+eps).length,
  lowerLiving:data.filter(x=>x[key].signals.living<x.start.signals.living-eps).length,
  higherRays:data.filter(x=>x[key].signals.privateRays>x.start.signals.privateRays).length,
  failures:Object.fromEntries(failures)};
}

function attempts(logs) {
 const refused=logs.filter(t=>!t.ok);
 assert.ok(logs.every(t=>t.reason?.trim()));
 const count=re=>refused.filter(t=>re.test(t.reason)).length;
 return {total:logs.length,refused:refused.length,light:count(/свет/),privacy:count(/обзор|лучи/),
  geometry:count(/геометрия/),lost:count(/applied/),improving:logs.filter(t=>t.reason==='Допустимое улучшение').length};
}

export async function collect() {
 await import('../gf85/engine.mjs');
 const {lib}=await import('../gf84/run.mjs');
 const {generate,roofAt}=await import('../fresh/synth/core.mjs');
 const {outlets}=await import('../fresh/synth/outlets31.mjs');
 const {inspectDrain}=await import('../gf8/linked/drain.mjs');
 const {houses,records}=read('../gf86/web/data');
 const data=[],extra=[],seen=new Set();
 for(const house of Object.keys(houses).sort()){
  const source=houses[house];
  const strict=read('rows/'+house),scenario=read('optional/'+house);
  assert.equal(strict.id,house);
  assert.equal(scenario.id,house);
  assert.deepEqual(strict.jobs.map(x=>x.job).sort(),['color','garden','roof']);
  assert.deepEqual(scenario.jobs.map(x=>x.job).sort(),['color','roof']);
  const base=generate(lib,structuredClone(source.project.input));
  const drain=inspectDrain(base,{outletsFn:outlets,roofAtFn:roofAt});
  if(base.c.roof==='flat')assert.deepEqual(drain.lowWalls,[]);
  for(const item of strict.jobs) {
   const {id,job,start,best,menu}=item;
   const record=records.find(r=>r.id===id);
   assert.equal(house,record.house);
   assert.equal(item.text,record.text);
   assert.ok(!seen.has(id));
   seen.add(id);
   const more=scenario.jobs.find(x=>x.id===id);
   if(job!=='garden'){
    assert.deepEqual(more.start,start);
    assert.deepEqual(more.menu,menu);
    extra.push(...more.log);
   }
   const optional=more?.best??best;
   const frozen=locked(job,start);
   const rows=source.groups[record.target].filter(x=>x.ok);
   for(const t of [...rows,start,menu,best]) {
    const p=applyPatch(source.project,t.patch);
    if(job!=='garden')assert.deepEqual(p.input.fixed,source.project.input.fixed);
    if(job==='color')assert.equal(t.facts.covered,drain.covered);
    for(const i of frozen)assert.equal(t.rules[i].pass,false);
   }
   for(const t of [menu,best,optional]){
    assert.ok(t.hash===start.hash||better(start,t));
    assert.ok(t.a>=start.a-eps);
    assert.equal(t.rules.length,12);
   }
   data.push({...item,house,optional,frozen,extra:more?.log??[]});
  }
 }
 assert.equal(data.length,90);
 const summary={};
 for(const group of ['all','roof','color','garden']){
  const sub=data.filter(x=>group==='all'||group===x.job);
  summary[group]=Object.fromEntries(['start','menu','best','optional'].map(key=>[key,stats(sub,key)]));
 }
 const n=data.reduce((a,x)=>a+x.frozen.length,0);
 summary.bound={locked:n,upper:100*(1-n/(12*data.length))};
 summary.attempts={standard:attempts(data.flatMap(x=>x.log)),extra:attempts(extra)};
 return {data,summary};
}

const failures=x=>x.rules.flatMap(r=>r.pass===false?[r.label]:[]).join(', ')||'—';
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const {data,summary}=await collect();
 const lines=[['дом','задание','просьба','S до','S после','A до','A после','A с разрешением','неизменяемые замечания','остаток','остаток с разрешением']];
 const log=[['дом','задание','права','раунд','вариант','допущен','причина','S','A']];
 for(const x of data){
  lines.push([x.house,x.id,x.text,x.start.s,x.best.s,x.start.a,x.best.a,x.optional.a,
   x.frozen.map(i=>x.start.rules[i].label).join(', ')||'—',failures(x.best),failures(x.optional)]);
  for(const name of ['log','extra'])for(const t of x[name])
   log.push([x.house,x.id,name==='extra'?'дополнительные':'штатные',t.round,t.label,t.ok,t.reason,t.s??'—',t.a??'—']);
 }
 for(const [name,items] of [['decisions',lines],['attempts',log]])
  writeFileSync(root+name+'.tsv',items.map(row=>row.join('\t')).join('\n')+'\n');
 writeFileSync(root+'summary.json',JSON.stringify(summary,null,2)+'\n');
 console.log(summary.all.best,summary.all.optional,summary.bound,summary.attempts);
}

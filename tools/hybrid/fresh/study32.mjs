import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {reference32,compare32,measure32,mean} from './calibration32.mjs';
import {generate} from './synth/core.mjs';
import {check31} from './synth/check31.mjs';
import {profiles21} from './synth/styles21.mjs';
import {link25} from './synth/project25.mjs';
import {protocol31} from './synth/rank31.mjs';

const [site,fresh,out]=process.argv.slice(2);
if(!out)throw Error('node tools/hybrid/fresh/study32.mjs SITE31 FRESH OUT');
const hash=data=>createHash('sha256').update(data).digest('hex');
const read=path=>JSON.parse(readFileSync(path));
const write=(name,v)=>writeFileSync(out+'/'+name+'.json',JSON.stringify(v)+'\n');
const lib=read(site+'/catalog.json');
const registry=read('docs/hybrid/passports.json').projects;
const refs={},pools={},rejections={},versions={catalog:hash(JSON.stringify(lib))};
const strata={kit:'bim_demo',skr:'permit_example',lev2:'design_wip',lev3:'design_wip'};
for(const [id,stratum] of Object.entries(strata)){
 const bytes=readFileSync(fresh+'/passports/'+id+'.json');
 const doc=JSON.parse(bytes);
 assert.equal(hash(bytes),registry[id].version);
 assert.equal(doc.project,id);
 for(const key of ['family','scope','train'])assert.equal(doc[key],registry[id][key]);
 assert.equal(doc.stratum,stratum);
 const path=stratum==='design_wip'?'/lev/cases/':'/cases/';
 const raw=readFileSync(fresh+path+id+'/given.json');
 const given=hash(raw);
 assert.equal(given,doc.tasks[id].hashes.given);
 const walls=JSON.parse(raw);
 const n=new Set(walls.map(w=>w.level)).size;
 for(let level=0;level<n;level++){
  const floor=walls.filter(w=>w.level===level);
  assert.deepEqual(floor.map(w=>w.side).sort(),['E','N','S','W']);
  assert.ok(floor.every(w=>Number.isFinite(w.length)&&w.length>0));
 }
 const run=walls.reduce((sum,w)=>sum+w.length,0);
 refs[id]={...reference32(doc,n,run),version:registry[id].version,given};
}

function projectMetrics(h){
 const {plan,floors,width,depth,level,roof,rise,material,theme}=h.c;
 const entries=h.walls.flatMap(w=>w.openings.filter(o=>o.kind==='entry').map(o=>o.u/w.length));
 return {...measure32(h),plan,floors,width,depth,level,roof,rise,material,theme,
  colour:h.colors.main,windowRatio:h.metrics.windowRatio,entry:entries[0],entries:entries.length};
}

const inventory=[];
assert.equal(profiles21.length,24);
for(const {id:style} of profiles21){
 const {pool,rejected,options}=read(site+'/pools/free-'+style+'.json');
 assert.deepEqual(options,{...protocol31,mode:'free',style});
 assert.deepEqual([...pool,...rejected].map(r=>r.id).sort((a,b)=>a-b),
  Array.from({length:options.budget},(_,i)=>i));
 versions[style]=hash(JSON.stringify({options,pool,rejected}));
 rejections[style]=rejected.map(({id,reason})=>({id,reason}));
 pools[style]=pool.map(row=>{
  const h=generate(lib,structuredClone(row.project.input));
  const audit=check31(h);
  for(const key of Object.keys(audit))assert.deepEqual(audit[key],row[key],style+' / '+row.id+' '+key);
  const stats=projectMetrics(h);
  assert.equal(stats.windows,audit.windows);
  inventory.push({style,id:row.id,score:row.score,applied:row.applied,...stats});
  return {...row,...stats};
 });
 console.log('profile',style,pool.length);
}

function summary(rows){
 const valid=rows.filter(r=>!r.base.missing&&!r.variant.missing);
 const aggregate=method=>{
  const avg=fn=>mean(valid.map(r=>fn(r[method])));
  const keys=['error','spread','densityError','score','roofs','plans'];
  const jointErrors=valid.every(r=>r[method].jointErrors)?
   [0,1].map(i=>avg(r=>r.jointErrors[i])):null;
  return {errors:[0,1,2].map(i=>avg(r=>r.errors[i])),jointErrors,
   ranges:[0,1,2].map(i=>avg(r=>r.ranges[i])),
   ...Object.fromEntries(keys.map(key=>[key,avg(r=>r[key])]))};
 };
 const delta=valid.map(r=>r.variant.error-r.base.error);
 return {complete:delta.length,lowerBound:mean(valid.map(r=>r.lowerBound)),better:delta.filter(x=>x< -1e-9).length,
  worse:delta.filter(x=>x>1e-9).length,base:aggregate('base'),variant:aggregate('variant')};
}

const directions={},rows=[],detail={};
for(const [from,anchor] of Object.entries(refs)){
 for(const [to,target] of Object.entries(refs)){
  if(anchor.family===target.family)continue;
  const key=from+'-'+to;
  detail[key]=profiles21.map(({id:style})=>({style,...compare32(pools[style],anchor,target)}));
  directions[key]=summary(detail[key]);
  if(!['kit-lev3','lev2-skr'].includes(key))continue;
  const {id:style,label}=profiles21.find(p=>p.id===1);
  const first=detail[key].find(r=>r.style===style);
  for(const method of ['base','variant']){
   const attempt=first[method].ids[0];
   const {project,garden}=pools[style].find(r=>r.id===attempt);
   const id=key+'-'+method;
   rows.push({id,style,label,method,attempt,garden,image:id+'.webp',href:'../'+link25(project)});
  }
 }
}
assert.equal(Object.keys(directions).length,10);
mkdirSync(out,{recursive:true});
write('inventory',inventory);
write('rejections',rejections);
write('detail',detail);
write('rows',rows);
write('report',{versions,accepted:inventory.length,refs,directions});

import assert from 'node:assert/strict';
import {copyFileSync,mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {freePool,hash} from '../pool32.mjs';
import {profiles21} from '../synth/styles21.mjs';
import {catalog21} from '../synth/registry21.mjs';
import {link25} from '../synth/project25.mjs';
import {plots} from '../synth/yard.mjs';
import {configCheck,checkRelease} from './candidate.mjs';
import {select} from './select.mjs';

const [site,wave,work,settings]=process.argv.slice(2);
const read=file=>JSON.parse(readFileSync(file));
const save=(file,data)=>writeFileSync(work+'/'+file+'.json',JSON.stringify(data),{flag:'wx'});
const config=read(settings);
configCheck(config);
const {lib}=load(site);
const names=new Map(catalog21.map(([id,,,label])=>[id,label]));
const counts=(rows,get)=>Object.fromEntries(Object.entries(Object.groupBy(rows,get)).map(([k,a])=>[k,a.length]));
const prior=new Set();

for(const {id} of profiles21){
 const recent=read(wave+'/'+id+'.json');
 assert.deepEqual(recent.options,{style:id,mode:'free',seed:32100,budget:50});
 for(const r of [...freePool(site,id),...recent.pool])prior.add(hash(r.signature));
}

function attempts(style){
 const batch=read(work+'/pool/'+style+'.json');
 assert.deepEqual(batch.config,config);
 assert.equal(batch.rows.length,config.budget);
 batch.rows.forEach((r,i)=>{
  assert.equal(r.style,style);
  assert.equal(r.id,'p'+String(style).padStart(2,'0')+'-'+(config.seed+i));
  if(!r.reason&&prior.has(r.signature))r.reason='Повтор объёма из 3.1 или 3.2';
 });
 return batch.rows;
}

function card(r){
 const {id,style,project,grade,garden,neighbours,applied,skipped,openings,floors}=r;
 const {width,depth}=project.input;
 const material=lib.materials[r.material].title??lib.materialNames[r.material];
 assert.ok(material);
 return {id,style,label:profiles21.find(p=>p.id===style).label,plan:lib.plans[r.plan].name,
  roof:lib.roofs[r.roof],material,plot:plots[r.plot].name,width,depth,grade,garden,neighbours,
  applied,skipped,openings,floors,hash:hash(project),image:'images/'+id+'.webp',href:'studio/'+link25(project),
  labels:Object.fromEntries([...applied,...skipped].map(code=>[code,names.get(code)]))};
}

const all=config.styles.flatMap(attempts),pool=all.filter(r=>!r.reason);
const {rows,report}=select(pool,config);
checkRelease(rows,config);
const flat=data=>counts(data.filter(r=>r.roof==='flat'),r=>r.style);
const byMethod=Object.fromEntries(Object.entries(report).map(([k,v])=>[k,flat(pool.filter(r=>v.ids.includes(r.id)))]));
const neighbours=Object.groupBy(all,r=>r.project.input.neighbours.length);
const audit={config,priorVolumes:prior.size,attempts:all.length,available:pool.length,
 volumes:new Set(pool.map(r=>r.signature)).size,sourceHash:hash(all),
 rejected:counts(all.filter(r=>r.reason),r=>r.reason),
 byNeighbours:Object.fromEntries(Object.entries(neighbours).map(([k,a])=>[k,counts(a,r=>r.reason??'accepted')])),
 roofs:counts(pool,r=>r.roof),flatByStyle:{pool:flat(pool),...byMethod},
 methods:report,training:false};
mkdirSync(work+'/site');
mkdirSync(work+'/site/studio');
copyFileSync(site+'/index.html',work+'/site/studio/index.html');
save('choices',rows);
save('site/projects',rows.map(card));
save('site/report',audit);
console.log('selected',rows.length,'/',pool.length,'/',all.length,hash(rows));

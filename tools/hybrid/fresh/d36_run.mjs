import {writeFileSync,mkdirSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {homes,validate} from './volumes.mjs';
import {variants,review,controls,profile,calibration,alignment} from './d36.mjs';

const dir='tmp/hybrid/fresh/d36';
mkdirSync(dir,{recursive:true});
const rows=[],checks=[],diffs=[];
function catchMessage(check){
 try{check();return 'pass'}catch(e){return e.message}
}
function record(h,key,v){
 review(h,v);
 const info=profile(h,v);
 rows.push({home:h.id,key,...info});
 h.parts.forEach((p,i)=>p.rows.forEach((row,j)=>row.forEach((o,k)=>{
  const updated=v.parts[i].rows[j][k];
  if(JSON.stringify(o)!==JSON.stringify(updated))
   diffs.push({home:h.id,key,block:i,face:j,index:k,before:o,after:updated});
 })));
 if(v.tone)diffs.push({home:h.id,key,block:'all',face:'all',index:'wall',before:'original',after:JSON.stringify(v.tone)});
}
for(const h of homes){
 for(const [key,v] of Object.entries(variants(h)))record(h,key,v);
 for(const {name,error,bad} of controls(h)){
  const fixed=catchMessage(()=>review(h,bad));
  assert.equal(fixed,error);
  checks.push({home:h.id,name,geometry:catchMessage(()=>validate(bad)),fixed});
 }
}
function table(file,records){
 const lines=[Object.keys(records[0]),...records.map(r=>Object.values(r).map(x=>x??'NA'))];
 writeFileSync(file,lines.map(row=>row.join('\t')).join('\n')+'\n');
}
table('docs/hybrid/d36-metrics.tsv',rows);
table('docs/hybrid/d36-checks.tsv',checks);
table(dir+'/changes.tsv',diffs);
console.log(rows.length,'solutions,',checks.length,'controls, D35 passes',checks.filter(c=>c.geometry==='pass').length);
const align=[],original=[];
for(const h of homes){
 for(const [key,v] of Object.entries(variants(h)).slice(0,4)){
  original.push({home:h.id,key,...profile(h,calibration(h,key))});
  for(const scope of ['level','block','face'])for(const regular of [false,true])
   align.push({home:h.id,key,...alignment(v,scope,regular)});
 }
}
table('docs/hybrid/d36-alignment.tsv',align);
table('docs/hybrid/d36-calibration.tsv',original);

// Enumerate distinct displays reachable in the checked sessions, without weighting by frequency.
import {schedule} from './d36_pairs.mjs';
const types=new Map();
for(let seed=1;seed<=2000;seed++){
 for(const {home,factor,a,b,white} of schedule(seed)){
  const [left,right]=[a,b].sort();
  const entry={home,factor,left,right,white:Number(white)};
  types.set(Object.values(entry).join('/'),entry);
 }
}
assert.equal(types.size,74);
table('docs/hybrid/d36-displays.tsv',[...types.keys()].sort().map(key=>types.get(key)));

import assert from 'node:assert/strict';
import {cpSync,readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {inspect} from '../corpus33/candidate.mjs';
import {siteSvg} from '../arch34/site.mjs';
import {hash} from '../pool32.mjs';
import {sheet} from '../synth/core.mjs';
import {link25} from '../synth/project25.mjs';
import {checkPlan,planSvg} from '../arch35/plan.mjs';
import {garage} from '../arch35/garage.mjs';
import {layout,owners,diff} from './grid.mjs';

const [studio,source,dest]=process.argv.slice(2);
const {lib}=load(studio);
const json=name=>JSON.parse(readFileSync(name+'.json'));
const save=(name,data)=>writeFileSync(name,typeof data==='string'?data:JSON.stringify(data),{flag:'wx'});
mkdirSync(dest);
const cards=json(source+'/projects');
assert.equal(new Set(cards.map(c=>c.id)).size,cards.length);
assert.equal(new Set(cards.map(c=>c.signature)).size,cards.length);

function derive(card,plan,before,original){
 const rejected=[];
 if(card.native){
  const {observed,row}=inspect(lib,before,card.style,card.id);
  checkPlan(plan,observed.geometry);
  assert.deepEqual(original.walls,observed.geometry.walls);
  return {project:before,observed,row,reserve:'native',rejected};
 }
 for(const reserve of [-1,0,.1,.2]){
  const project={...before,input:{...before.input,fixed:layout(original,reserve)}};
  try{
   const {observed,row}=inspect(lib,project,card.style,card.id);
   checkPlan(plan,observed.geometry);
   return {project,observed,row,reserve,rejected};
  }catch(e){
   if(e.constructor!==Error&&e.constructor.name!=='Constraint')throw e;
   rejected.push(e.message);
  }
 }
 throw Error(rejected.join(' / '));
}
function convert(card){
 const {id}=card,old=source+'/houses/'+id+'/',dir=dest+'/'+id+'/';
 const plan=json(old+'plan'),before=json(old+'project'),original=json(old+'observed').geometry;
 assert.equal(hash(before),card.hash);
 const {observed,row,project,reserve,rejected}=derive(card,plan,before,original),h=observed.geometry;
 assert.equal(row.signature,card.signature);
 assert.deepEqual(owners(original,plan.zones),owners(h,plan.zones));
 assert.deepEqual(garage(observed.plan.zones,h.c.seed%4===0),card.garage);
 assert.deepEqual(h.walls.map(w=>w.openings),project.input.fixed);
 const changes={reserve,rejected,...diff(original,h),source:card.hash,added:row.applied.filter(n=>!card.applied.includes(n)),
  removed:card.applied.filter(n=>!row.applied.includes(n))};
 mkdirSync(dir);
 cpSync(old+'roof.svg',dir+'roof.svg');
 cpSync(old+(card.native?'free.svg':'sheet.svg'),dir+'before.svg');
 for(const f of plan.floors)save(dir+'floor'+f.floor+'.svg',planSvg(plan,h,f.floor));
 save(dir+'sheet.svg',sheet(h));
 save(dir+'site.svg',siteSvg(observed,card.garage));
 for(const [name,v] of Object.entries({observed,plan,project,changes}))save(dir+name+'.json',v);
 const {applied,skipped,openings,windows,material}=row;
 return {applied,skipped,openings,windows,material,hash:hash(project),href:'studio/'+link25(project)};
}
function attempt(card){
 const {id,style,seed,width,depth,floors,scheme,label,area,outline,roof,roofText,plot,garden,
  neighbours,grade,garage,image,signature}=card;
 const base={id,style,seed,width,depth,floors,scheme,label,area,outline,roof,roofText,plot,garden,
  neighbours,grade,garage,image,signature};
 try{return {...base,...convert(card)};}
 catch(e){
  if(e.constructor!==Error&&e.constructor.name!=='Constraint')throw e;
  return {...base,error:e.message};
 }
}
const result=cards.map(attempt);
save(dest+'/rows.json',result);
console.log(result.length,result.filter(r=>r.error).map(r=>[r.id,r.error]));

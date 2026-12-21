import assert from 'node:assert/strict';
import {writeFileSync,readFileSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {decorate,checkRelease} from '../corpus33/candidate.mjs';
import {prepare} from '../arch34/selection.mjs';
import {build} from '../arch35/candidate.mjs';
import {choose} from '../arch35/series.mjs';
import {makePlan} from './rooms.mjs';
import {compact} from './compact.mjs';
import {alternate} from './alternate.mjs';
import {catalogue} from './catalogue.mjs';
import {schedule,dimensions,classify} from './shape.mjs';

const [studio,dir,start,rotation,part]=process.argv.slice(2);
const final=process.env.GF37_FINAL==='1';
const {lib}=load(studio),jobs=schedule(start,Number(rotation),final);
const save=(name,data)=>writeFileSync(dir+'/'+name+'.json',JSON.stringify(data),{flag:'wx'});
const read=name=>JSON.parse(readFileSync(dir+'/'+name+'.json'));

function prepareBase(raw,slot,i){
 const base=prepare(raw,slot,i),c=base.input;
 Object.assign(c,dimensions(slot.outline,slot.seed+i,slot.small));
 if(slot.plan==='bar')delete c.points;
 if(c.depth>9)base.yard.grade=0;
 c.span=Math.min(c.span,c.width-2);
 if(slot.small){
  c.deck='none';
  c.canopy=false;
  delete c.decks;
 }else if(slot.plan!==slot.outline){
  delete c.decks;
 }else if(c.decks){
  const deck=c.decks[0],end=slot.plan==='bar'?c.width/2:c.points[deck.wall][0]*c.width;
  deck.span=Math.min(3.2,end-1);
  deck.u=slot.plan==='bar'?c.width-end/2:end/2;
 }
 return decorate(base,c.neighbours.length,c.seed);
}

function collect(slot){
 const attempts=[],found=[],path=slot.id;
 const options=slot.outline===slot.plan?{prepareBase}:{prepareBase,layout:makePlan};
 if(final){
  options.projectWindows=catalogue;
  if(slot.small)options.layout=compact;
  else if(slot.outline!==slot.plan&&slot.alternate)options.layout=alternate;
 }
 for(let i=0;i<24&&found.length<2;i++){
  const seed=slot.seed+i;
  try{
   const data=build(lib,slot,i,options);
   assert.equal(classify(data.plan.pts),slot.outline);
   attempts.push({seed,signature:data.row.signature});
   found.push(data);
  }catch(e){
   if(e.constructor!==Error&&e.constructor.name!=='Constraint')throw e;
   attempts.push({seed,error:e.message});
  }
 }
 console.log(path,slot.outline,found.length,attempts.length,attempts.find(a=>a.error)?.error??'');
 save(path,{attempts,found});
 if(!found.length)throw Error('Дефицит '+path);
}

function finish(){
 const used=[],plans=new Set(),log=[];
 for(const slot of jobs){
  const {attempts,found}=read(slot.id);
  const items=found.filter(v=>!plans.has(JSON.stringify(v.plan.pts)));
  assert.ok(items.length,'Повтор плана '+slot.id);
  const pick=items[choose(items.map(v=>v.row),used,true)];
  plans.add(JSON.stringify(pick.plan.pts));
  used.push(pick.row);
  save(slot.id+'-pick',pick);
  log.push({id:slot.id,outline:slot.outline,floors:slot.floors,seed:pick.seed,attempts});
 }
 checkRelease(used,{styles:[...new Set(jobs.map(s=>s.style))],quota:1});
 save('selection',{start:Number(start),rotation:Number(rotation),log});
}
if(part==='finish')finish();
else{
 const [i,n]=part.split('/').map(Number);
 jobs.forEach((s,j)=>{if(j%n===i)collect(s)});
}

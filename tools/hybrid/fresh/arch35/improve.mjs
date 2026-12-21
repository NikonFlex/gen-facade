import assert from 'node:assert/strict';
import {generate} from '../synth/core.mjs';
import {inspect} from '../corpus33/candidate.mjs';
import {diagnose} from '../arch34/facadeStudy.mjs';
import {variant} from '../arch34/audit.mjs';
import {checkPlan} from './plan.mjs';
import {measureFacade} from './facade.mjs';
import {variants} from './refine.mjs';
import {styleOptions,evidence} from './style.mjs';
import {guard,selectJoint,record,losses} from './joint.mjs';
import {profiles21} from '../synth/styles21.mjs';

function invariant(h,plan){
 return h.walls.map(w=>w.openings.map(o=>{
  if(o.kind!=='window')return o;
  const {u,width,...rest}=o;
  const zone=plan.zones.find(z=>z.floor===1+Math.floor(o.b/h.c.level)&&z.wall===w.index&&
   u-width/2>=z.from-1e-7&&u+width/2<=z.to+1e-7);
  assert.ok(zone);
  return {...rest,room:zone.id};
 }));
}

export function improve(lib,card,project,plan,old,refine){
 const {id,style}=card,cache=new Map(),inputs=new Map();
 const [composition,rhythm,order]=old.previous.name.split('/');
 const input={...project.input,composition,rhythm,order};
 if(old.previousFixed)input.fixed=old.previousFixed;
 const house=generate(lib,input),shape=invariant(house,plan);
 const profile=profiles21[style-1].items;
 function evaluate(name,c,h=generate(lib,c)){
  checkPlan(plan,h);
  assert.deepEqual(invariant(h,plan),shape);
  const study=diagnose(h,plan,cache),codes=profile.filter(k=>study.applied.includes(k));
  const result=record(name,study,measureFacade(h),codes);
  result.recipe=evidence(h,style);
  inputs.set(result,c);
  return result;
 }
 const base=evaluate('3.4',input,house);
 for(const key of ['layout','light','axes','privateRays'])assert.equal(base[key],old.previous[key]);
 assert.deepEqual(base.quality,old.previous.composition35);
 const tries=[];
 for(const {name,fixed} of variants(house,plan)){
  const row=variant(()=>evaluate(name,{...input,fixed:refine?refine(fixed):fixed}));
  if(row.error){tries.push({name,error:row.error});if(name==='lock')break;continue}
  if(name==='lock')assert.equal(row.layout,base.layout);
  row.blocked=guard(base,row);
  tries.push(row);
 }
 const picked=selectJoint(base,tries);
 const options=card.evidence.house.length?[]:styleOptions(inputs.get(picked),style);
 const styles=options.map(({name,input})=>{
  const row=variant(()=>evaluate(name,input));
  if(row.error)return {name,error:row.error};
  assert.equal(row.layout,picked.layout);
  row.blocked=[...new Set([...guard(base,row),...guard(picked,row)])];
  if(picked.recipe.some(n=>!row.recipe.includes(n)))row.blocked.push('рецепт');
  return row;
 });
 const selected=styles.reduce((a,b)=>!b.error&&!b.blocked.length&&b.recipe.length>a.recipe.length?b:a,picked);
 const next={...project,input:inputs.get(selected)};
 const {row}=inspect(lib,next,style,id);
 assert.equal(row.signature,card.signature);
 const audit={id,known:card.changed,base,first35:record('3.5',old.selected,old.selected.composition35,
  card.evidence.house),tries,styles,pick:picked.name,selected,losses:losses(base,selected),
  styleChange:selected!==picked,styleLosses:losses(picked,selected)};
 return {project:next,audit};
}

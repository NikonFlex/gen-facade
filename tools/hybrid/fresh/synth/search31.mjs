import {generate,Constraint} from './core.mjs';
import {project24} from './project24.mjs';
import {restore25,link25,snapshot25} from './project25.mjs';
import {alternatives,styles,plots} from './yard.mjs';
import {context} from './yardChoice.mjs';
import {recommendGarden} from './garden24.mjs';
import {profiles21} from './styles21.mjs';
import {proposals31} from './proposals31.mjs';
import {check31} from './check31.mjs';
import {methods31,rank31,protocol31} from './rank31.mjs';

export function sample31(lib,style){
 const card=lib.houses.find(c=>c.id==='bar-2-1-'+style);
 const yard=project24(lib.houses,new URLSearchParams({house:card.id}));
 return snapshot25(card.input,yard,[.65,.3,1],true);
}

function site(lib,h,yard){
 if(h.c.site||h.c.grade)throw Error('Для сада отключите отдельную схему подхода и уклон дома');
 const card=lib.houses.find(c=>c.id===yard.house);
 const garden=yard.garden==='auto'?recommendGarden(card.style).index:Number(yard.garden);
 context(h,plots[yard.plot].ring,yard.front);
 // alternatives validates every layout. Lighting can reorder them, not add a layout.
 const plans=alternatives(plots[yard.plot],styles[garden],yard.grade,h);
 if(!plans[yard.row??0])throw Error('Нет подходящей площадки для сада');
 return styles[garden].name;
}

function evaluate(h,audit,profile){
 const {c}=h;
 const hits=profile.items.filter(id=>audit.applied.includes(id));
 const rules=hits.length/profile.items.length;
 const shift=h.metrics.balance.walls[0].all.abs;
 const balance=shift===null?0:Math.max(0,1-2*shift);
 const score=(rules+Number(audit.outlets>0)+balance)/3;
 const features=[c.plan,c.floors,c.roof,c.gableForm??'',c.deck,c.finish,c.grid,c.casing,
  h.blocks.length,Math.round(c.rise*2),Math.round(audit.windows/4)];
 return {rules,score,balance,features,hits};
}

function candidate(lib,project,context,id){
 const p=restore25(lib.houses,link25(project));
 const h=generate(lib,p.input);
 const audit=check31(h,context.reference);
 if(!audit.applied.length)throw Error('Нет применённых деталей');
 const garden=site(lib,h,p.yard);
 const metrics=evaluate(h,audit,context.profile);
 return {id,project:p,garden,...audit,...metrics};
}

function prepare(lib,base,options){
 const profile=profiles21.find(p=>p.id===options.style);
 if(!profile)throw Error('Неизвестный профиль');
 const fixed=options.mode==='fixed';
 if(fixed&&!base)throw Error('Откройте исходный проект');
 const reference=fixed?generate(lib,structuredClone(base.input)):null;
 const source=fixed?structuredClone(base):null;
 if(fixed&&!source.input.fixed?.length){
  source.input.fixed=structuredClone(reference.walls.map(w=>w.openings));
  source.input.keep=[];
 }
 return {reference,profile,projects:proposals31(lib,source,options)};
}

export async function search31(lib,base,request,progress){
 const options={...protocol31,...request};
 const context=prepare(lib,base,options);
 const pool=[],rejected=[];
 for(const [id,project] of context.projects.entries()){
  if(progress&&id%5===0)await progress(id,options.budget);
  try{
   pool.push(candidate(lib,project,context,id));
  }catch(error){
   if(!(error instanceof Constraint)&&error.constructor!==Error)throw error;
   rejected.push({id,project,reason:error.message});
  }
 }
 const methods=Object.fromEntries(methods31.map(key=>[key,rank31(pool,key,options)]));
 return {pool,rejected,methods};
}

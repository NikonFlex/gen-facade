import {requireRule} from './rules.mjs';
import {detailSpec,validateDetails} from './details.mjs';

const check=(ok,message)=>requireRule(ok,'Подбор наличников · '+message);
const scopes=['house','wall','floor','window'];
function settings(lib,c){
 const p=c.casingFit;
 check(c.fixed!==null,'сначала закрепите проёмы');
 check(p&&typeof p==='object'&&Object.keys(p).every(k=>['scope','allowed','fallback'].includes(k))&&scopes.includes(p.scope),'поля или масштаб');
 const {scope,allowed={},fallback=lib.casingFallback[c.casing]??[]}=p;
 const valid=a=>Array.isArray(a)&&a.every(x=>typeof x==='string'&&Object.hasOwn(lib.casings,x))&&new Set(a).size===a.length;
 check(valid(fallback)&&!fallback.includes(c.casing),'список замен');
 check(allowed&&typeof allowed==='object'&&!Array.isArray(allowed)&&Object.entries(allowed).every(([k,v])=>Object.hasOwn(lib.layout.uses,k)&&valid(v)),'список по назначению');
 const choices=[c.casing,...fallback].map(casing=>({casing,spec:detailSpec(lib,{...c,casing})}));
 return {scope,allowed,choices};
}
export function prepareTrim(lib,h){
 const policy=settings(lib,h.c);
 // Compose fixed openings with no casing first. Sills and glazing are mandatory.
 h.detail={...h.detail,side:0,depth:0,head:0};
 return policy;
}
function windows(h,scope){
 return h.walls.flatMap(w=>w.openings.flatMap((o,index)=>{
  if(o.kind!=='window')return [];
  const wall=w.index,floor=1+Math.floor(o.b/h.c.level);
  const z=h.c.rooms.find(r=>r.wall===wall&&r.floor===floor&&o.u>=r.from&&o.u<=r.to);
  const group={house:'all',wall:'w'+wall,floor:'f'+floor,window:wall+'/'+index}[scope];
  return [{wall,index,floor,u:o.u,group,use:z?.use??null}];
 }));
}
export function fitTrim(h,policy,clear){
 const {scope,allowed,choices}=policy;
 const items=windows(h,scope),failures=[];
 const groups=new Map(items.map(item=>[item.group,0]));
 const local=h.walls.map(()=>[]),addresses=h.walls.map(()=>[]);
 for(const item of items)addresses[item.wall][item.index]=item;
 // All members see the same snapshot. Both endpoints of a collision
 // participate even when the first one could resolve it on its own.
 for(let round=0;;round++){
  const failed=new Set();
  function reject(item,reason){
   const {wall,index,casing,group}=item;
   failures.push({round,wall,index,casing,reason});
   failed.add(group);
  }
  for(const item of items){
   const option=choices[groups.get(item.group)];
   local[item.wall][item.index]=option;
   item.casing=option.casing;
   if(item.use&&Object.hasOwn(allowed,item.use)&&!allowed[item.use].includes(item.casing))
    reject(item,'Не разрешено для комнаты '+item.use);
  }
  for(const w of h.walls)validateDetails(h,w,clear,local[w.index],(i,msg)=>reject(addresses[w.index][i],msg));
  if(!failed.size)break;
  let advanced=false;
  for(const key of failed){
   const next=groups.get(key)+1;
   if(next<choices.length){groups.set(key,next);advanced=true}
  }
  check(advanced,'нет допустимой замены. '+[...new Set(failures.map(f=>f.reason))].join(', '));
 }
 h.localTrim=local;
 h.detail=choices[0].spec;
 const requested=h.c.casing,changed=items.filter(i=>i.casing!==requested).length;
 h.metrics.casingFit={scope,requested,changed,items,failures};
}

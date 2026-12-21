import {Constraint} from './synth/core.mjs';
import {compose} from './forms22.mjs';
import {verifyPlan} from './plan23.mjs';

// Each row is a demonstration hypothesis, in profile order.
// Maximum roof rise / eaves, landing span / facade width, projection (m).
const proportions=[
 [0,.48,1.9],[0,.44,1.7],[.46,.42,1.8],[.87,.36,1.7],
 [.55,.38,1.8],[.72,.33,1.5],[.49,.57,2.1],[.51,.61,2.1],
 [.81,.34,1.6],[.76,.46,1.8],[.53,.52,2],[.62,.45,1.7],
 [.47,.43,1.8],[.43,.38,1.6],[.86,.34,1.5],[.55,.29,1.4],
 [.68,.27,1.3],[.75,.65,2.2],[.58,.65,2.45],[.33,.58,2.2],
 [.45,.53,2.1],[.64,.32,1.6],[.49,.43,1.8],[.43,.36,1.7]
];
function roof(c,ratio,id){
 if(id===19&&c.plan==='bar'){
  if(c.floors===1)c.roof='hip';
  else c.rise=Math.max(c.rise,2.8);
 }
 if(id===15&&c.plan==='cut')c.roof='hip';
 if(['wing','court','bay'].includes(c.plan)){
  if([10,11,18].includes(id))c.fold=.48;
  if([12,20].includes(id)){c.roof='flat';c.rise=.4}
 }
 if(c.roof==='flat')return;
 const span=c.roof==='hip'?Math.min(c.width,c.depth):c.width;
 const fall=c.rise*span/c.width;
 c.rise=+Math.max(.4,Math.min(fall,ratio*c.floors*c.level)).toFixed(3);
}
function details(c,id){
 const omit=new Set([114,115]);
 if(c.floors===1)omit.add(10);
 if(!['gable','shed'].includes(c.roof))omit.add(110);
 if(c.deck!=='both')for(const i of [94,95,105])omit.add(i);
 if(c.fixed)for(const i of c.decor.items)if(i>=22&&i<=36)omit.add(i);
 const add=({6:[75],12:[90],18:[90],19:[125],22:[45],24:[41]})[id]??[];
 if(c.plan!=='bar'||c.roof!=='gable'||c.gableForm)omit.add(125);
 const list=[...new Set([...c.decor.items,...add])];
 c.decor.items=list.filter(i=>i<149&&!omit.has(i));
}
function proposal(base,old,id){
 const c=structuredClone(old.input);
 c.level=base.c.level;
 const [ratio,width,depth]=proportions[id-1];
 roof(c,ratio,id);
 if([6,16,18,22,24].includes(id))c.deck='terrace';
 if(c.deck!=='none'){
  c.span=Math.min(c.width*width,2*Math.min(c.entryAt,1-c.entryAt)*c.width-.9);
  c.projection=depth;
  c.canopy=c.deck==='terrace'&&![7,24].includes(id);
 }
 if([13,14,16,17].includes(id)&&!c.fixed)c.order='wall';
 details(c,id);
 return c;
}
export function slide(row,level,limit){
 const copy=structuredClone(row),lower=row.filter(o=>o.kind==='window'&&o.b<level);
 const upper=copy.filter(o=>o.kind==='window'&&o.b>=level);
 const moves=upper.flatMap(o=>lower.map(p=>({o,p,d:Math.abs(o.u-p.u)}))).sort((a,b)=>a.d-b.d);
 const used=new Set();
 for(const {o,p,d} of moves){
  if(d>limit||used.has(o)||used.has(p))continue;
  used.add(o);used.add(p);
  if(d>.01)o.u=p.u;
 }
 return copy;
}
function matched(h){
 return h.composition.walls.reduce((n,w)=>n+(w.levels[1]?.axes??[]).filter(o=>o.matched).length,0);
}
function stable(a,b){
 return a.walls.every((w,i)=>{
  const row=b.walls[i].openings;
  return row.length===w.openings.length&&w.openings.every((o,j)=>{
   const p=row[j];
   return o.kind===p.kind&&o.b===p.b&&o.t===p.t&&o.width===p.width&&
    (o.kind==='window'&&o.b>=a.c.level||o.u===p.u);
  });
 });
}
function align(lib,result){
 const {h,input}=result;
 if(input.fixed||input.floors<2)return result;
 for(const limit of [.65,.35]){
  const keep=h.walls.map(w=>({wall:w.index,openings:slide(w.openings,h.c.level,limit)}));
  const changed=keep.filter(k=>k.openings.some((o,j)=>o.u!==h.walls[k.wall].openings[j].u));
  if(!changed.length)continue;
  const shapes=h.decor.log.filter(r=>r.status==='applied'&&r.id>=22&&r.id<=36);
  if(shapes.some(r=>changed.some(k=>k.wall===r.wall)))continue;
  try{
   const next=compose(lib,{...input,keep:changed});
   if(stable(h,next.h)&&matched(next.h)>matched(h))return next;
  }catch(e){if(!(e instanceof Constraint))throw e}
 }
 return result;
}
export function refine(lib,base,old,id){
 const c=proposal(base,old,id);
 const noExit=c.fixed&&c.floors===2&&[2,8,10,21].includes(id)&&
  !c.fixed[0].some(o=>o.kind==='exit'&&o.b===c.level);
 if(noExit){c.deck='terrace';c.canopy=true}
 const reason=noExit?'Нет совместимого выхода на балкон. Оставлена терраса.':null;
 const result=align(lib,compose(lib,c));
 verifyPlan(base,result.h,!!c.fixed);
 return {...result,reason};
}

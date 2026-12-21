import {profiles21} from './synth/styles21.mjs';

export const perStyle=5;

// Suppress minor dimensional perturbations as well as identical recolours.
function contour({pts}){
 const points=pts.map(pair=>pair.map(v=>Math.round(v*2)));
 const edges=points.map((p,i)=>[p,points[(i+1)%points.length]].sort());
 return edges.sort();
}
export function volumeKey({storeys,c}){
 return JSON.stringify([storeys.map(contour),c.floors,c.roof,Math.round(c.rise*2)]);
}
function diversity(rows,minimum,scope){
 for(const [key,n] of Object.entries(minimum)){
  const values=new Set(rows.map(r=>r[key]));
  if(values.has(undefined)||values.size<n)throw Error(scope+' · '+key+' < '+n);
 }
}
export function verifySelection(rows){
 const seen=new Set();
 for(const {id} of profiles21){
  const before=seen.size;
  const group=rows.filter(r=>r.style===id);
  for(const row of group)seen.add(row.key);
  const deficit=perStyle-(seen.size-before);
  if(deficit||group.length!==perStyle)throw Error('Профиль '+id+' · дефицит '+deficit);
  diversity(group,{plan:5,floors:2,width:3,depth:3,openings:3,garden:5,plot:3,grade:3},'Профиль '+id);
 }
 diversity(rows,{roof:4,material:10,plot:10,garden:7},'Витрина');
 if(rows.length!==seen.size)throw Error('Есть лишние проекты');
}

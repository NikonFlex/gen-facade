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
export function verifySelection(rows){
 const seen=new Set();
 for(const {id} of profiles21){
  const before=seen.size;
  const group=rows.filter(r=>r.style===id);
  for(const row of group)seen.add(row.key);
  const deficit=perStyle-(seen.size-before);
  if(deficit||group.length!==perStyle)throw Error('Профиль '+id+' · дефицит '+deficit);
 }
 if(rows.length!==seen.size)throw Error('Есть лишние проекты');
}

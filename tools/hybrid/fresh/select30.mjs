import {profiles21} from './synth/styles21.mjs';

export const perStyle=5;

// Compare dimensions independently of the position of rounding boundaries.
export function nearVolume(a,b){
 return a.plan===b.plan&&a.floors===b.floors&&a.roof===b.roof&&
  Math.max(Math.abs(a.width-b.width),Math.abs(a.depth-b.depth))<1;
}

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
 for(const [i,row] of rows.entries()){
  const other=rows.slice(0,i).find(r=>nearVolume(row,r));
  if(other)throw Error('Близкие габариты одного типа · '+other.id+' и '+row.id);
 }
 diversity(rows,{roof:4,material:10,plot:10,garden:7},'Витрина');
 if(rows.length!==seen.size)throw Error('Есть лишние проекты');
}

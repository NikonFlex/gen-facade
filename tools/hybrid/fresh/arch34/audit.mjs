import assert from 'node:assert/strict';
import {generate} from '../synth/core.mjs';
import {check31} from '../synth/check31.mjs';
import {hash} from '../pool32.mjs';

export function releaseCheck(rows){
 assert.equal(rows.length,24,'Неполная серия');
 for(const k of ['id','signature'])assert.equal(new Set(rows.map(r=>r[k])).size,24,'Повтор '+k);
 rows.forEach((r,i)=>{
  assert.equal(r.style,i+1);
  assert.equal(r.floors,1+i%2);
 });
}

export function conflicts(h,zones){
 const failed=[];
 for(const w of h.walls)for(const o of w.openings){
  const floor=1+Math.floor(o.b/h.c.level),left=o.u-o.width/2,right=o.u+o.width/2;
  const found=zones.filter(z=>z.wall===w.index&&z.floor===floor&&left>=z.from-1e-7&&right<=z.to+1e-7);
  if(found.length!==1)failed.push({wall:w.index,floor,left,right,kind:o.kind});
 }
 return failed;
}

export function variant(run){
 try{return run()}catch(error){
  if(error.constructor!==Error&&error.name!=='Constraint'&&error.constructor.name!=='Constraint')throw error;
  return {error:error.message};
 }
}

export function measure(h,zones){
 const checked=check31(h);
 const simple=h.c.roof==='gable'&&h.planes.length===2;
 const across=simple&&h.planes.every(([,b])=>b===0);
 const openings=h.walls.map(w=>w.openings.map(o=>[o.kind,o.u,o.b,o.t,o.width]));
 return {roof:h.c.roof,form:h.c.gableForm??null,planes:h.planes.length,
  commonGable:simple&&h.c.plan!=='bar',
  shortEaves:simple&&h.c.plan==='bar'?(across?h.c.width>h.c.depth:h.c.width<h.c.depth):null,
  volume:hash(checked.signature),layout:hash(openings),windows:checked.windows,
  openings:checked.openings,details:checked.applied.length,outlets:checked.outlets,
  cuts:h.decor.parts.filter(d=>d.cut).length,conflicts:conflicts(h,zones)};
}

export function controls(lib,original,h,plan){
 const observe=input=>variant(()=>measure(generate(lib,input),plan.zones));
 const current=h.c;
 const noRooms={...current,rooms:[]};
 const oldRoof={...current};
 for(const k of ['roof','rise','gableForm','ridgeAt','fold']){
  if(Object.hasOwn(original,k))oldRoof[k]=original[k];
  else delete oldRoof[k];
 }
 return {original:observe(original),noRooms:observe(noRooms),oldRoof:observe(oldRoof),
  final:measure(h,plan.zones)};
}

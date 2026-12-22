import assert from 'node:assert/strict';
import {order} from '../gf85/policy.mjs';

// Explicit requested actions take priority over words in incidental clauses.
export function intent(text,fallback) {
 const active=text.toLowerCase().split(/[,;.!]/)
  .filter(c=>!/устраива|остав|не трога|не нуж|уже (есть|устраива)|отменя|хорош|менять не/.test(c))
  .join(' ');
 if(/гостин|освещ|светл|япон|киото/.test(active))return 2;
 if(/скат|кровл|крыш/.test(active))return 0;
 if(/красн|фалу|falu/.test(active))return 1;
 return fallback;
}

export function keep(rows,steps,protect=true) {
 let best=0;
 for(const i of steps) {
  const x=rows[i],y=rows[best];
  if(!x.ok||x.points.some((p,k)=>p<y.points[k]-1e-6))continue;
  const delta=x.s-y.s;
  const belt=protect?Number(x.facts.belt)-Number(y.facts.belt):0;
  if(delta>1e-6||(Math.abs(delta)<=1e-6&&(belt||x.a-y.a||y.fields-x.fields)>0))best=i;
 }
 return best;
}

// Prefer lift before widening, and reserve a standalone entry if both roof proposals fail.
function queue(g,size) {
 if(g===0)return size===10?[7,1,5,2]:[10,1,5,2];
 if(g===1)return [1,4,2,3];
 return [8,1,7,5];
}

export function decide(groups,first,g,expanded) {
 const rows=groups[g];
 const steps=first?[[first.g,first.idx]]:[];
 const indices=first?.g===g?[first.idx]:[];
 const choices=expanded?queue(g,rows.length):order[g];
 for(const i of choices) {
  if(steps.length===4)break;
  if(indices.includes(i))continue;
  assert.ok(i<rows.length);
  steps.push([g,i]);
  indices.push(i);
 }
 assert.equal(steps.length,4);
 return {g,steps,pick:keep(rows,indices),unprotected:keep(rows,indices,false)};
}

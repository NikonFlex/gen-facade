import assert from 'node:assert/strict';
import {roundMeters} from '../gf5/geometry.mjs';

export function halfProject(base,{cm,changes,shifts,repair}){
 assert(cm===5&&changes.length>0&&changes.length===shifts.length);
 const p=structuredClone(base),seen=new Set(),original=[];
 for(const [j,[w,i]] of changes.entries()){
  const o=p.input.fixed[w][i],s=shifts[j],k=w+'/'+i;
  assert(o.kind==='window'&&(s===1||s===-1)&&!seen.has(k));
  seen.add(k);
  original.push([w,i,o.width,o.u]);
  o.width=roundMeters(o.width+.05);
  o.u=roundMeters(o.u+s*.025);
 }
 if(repair)p.input.gf824={...repair,original};
 return p;
}

export function checkHalf(base,project,living,{changes,shifts,extra}){
 const seen=new Set(changes.map(pair=>pair.join('/')));
 assert(seen.size===changes.length&&living.length&&living.every(pair=>seen.has(pair.join('/'))));
 assert.equal(extra,changes.length-living.length);
 const restored=structuredClone(project);
 for(const [j,[w,i]] of changes.entries()){
  const was=base.input.fixed[w][i],o=restored.input.fixed[w][i];
  assert(o.kind==='window'&&Math.abs(shifts[j])===1);
  assert(Math.abs(o.width-was.width-.05)<1e-7);
  assert(Math.abs(o.u-was.u-shifts[j]*.025)<1e-7);
  o.width=was.width;
  o.u=was.u;
 }
 assert.deepEqual(restored,base);
}

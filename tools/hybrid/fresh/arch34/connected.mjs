import assert from 'node:assert/strict';
function adjacent({box:[x,y,a,b]},[u,v]){
 const e=1e-7;
 return x-e<=u&&u<=a+e&&y-e<=v&&v<=b+e&&[x-u,y-v,a-u,b-v].some(t=>Math.abs(t)<e);
}
// Recover connectivity from actual door centres, independently of the plan generator's hub.
export function connected(f,entry){
 const ids=f.rooms.map(r=>r.id);
 const doors=f.partitions.flatMap(({a,b,doors})=>doors.map(({from,to})=>{
  const p=a.map((v,i)=>v+(b[i]-v)*(from+to)/2/Math.hypot(b[0]-a[0],b[1]-a[1]));
  const pair=f.rooms.filter(r=>adjacent(r,p));
  assert.equal(pair.length,2);
  return pair.map(r=>r.id);
 }));
 const starts=f.rooms.filter(r=>f.floor===1?adjacent(r,entry):r.name==='Лестница');
 assert.equal(starts.length,1);
 const seen=new Set([starts[0].id]);
 for(const id of seen)for(const edge of doors)if(edge.includes(id))edge.forEach(v=>seen.add(v));
 assert.equal(seen.size,ids.length);
 return doors;
}

import {series,observe,targets} from './d36_rows.mjs';

// The same observed heights under three different vertical offset patterns.
export function referenceRows(h,spread){
 const target=targets[h.id],equal=observe(h,target);
 const amplitude=spread/({3:3,4:2,5:2.5}[equal.length]);
 const clean=Object.fromEntries(Object.entries(series(h,amplitude)).map(([k,x])=>[k,observe(x,target)]));
 const steps=equal.map((o,i)=>o.map(v=>v+(i/(equal.length-1)-.5)*spread/1000));
 const mixed=clean.top.map((o,i)=>i<2?o:clean.low[i]);
 if(equal.length===3)mixed[2]=clean.low[2].map(v=>v+clean.top[1][0]-clean.low[1][0]);
 return {...clean,equal,steps,mixed};
}

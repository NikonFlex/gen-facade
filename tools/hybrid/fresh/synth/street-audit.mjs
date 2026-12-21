import {geometryOnly} from './core.mjs';
import assert from 'node:assert/strict';
import lib from './library.json' with {type:'json'};

const print=(...cols)=>console.log(cols.join('\t'));
print('profile','seed','entryGap','rooms','entry','right','both','blankRight','entryWindows','rightWindows','near','minGap');
const c=lib.streetExample;
for(const profile of ['tall','narrow','wide'])for(let seed=0;seed<12;seed++){
 for(const entryGap of [0,1.5,2.5]){
  const h=geometryOnly(lib,{...c,seed,profile,entryGap});
  const r=h.metrics.streetRooms.right,{rooms,entry,street,corner}=r.counts;
  assert.deepEqual([rooms,entry,street,corner],[5,3,3,1]);
  const blank=r.rooms.filter(x=>x.street&&!x.streetWindows);
  assert.deepEqual(blank.map(x=>x.id),['В']);
  const fixed=h.walls.map(w=>w.openings);
  const control=geometryOnly(lib,{...h.c,fixed,plot:{...c.plot,streets:{front:[0],left:[3]}}});
  assert.deepEqual(control.walls.map(w=>w.openings),fixed);
  assert.equal(control.metrics.streetRooms.left.counts.street,0);
  assert.deepEqual(control.metrics.streetRooms.left.proximity,r.proximity);
  const {windows}=r.proximity;
  assert.equal(windows[0].gap,Math.min(...windows.map(o=>o.gap)));
  assert.ok(windows.length&&windows.every(o=>o.floor===1&&o.gap>=entryGap-1e-8));
  const total=key=>r.rooms.reduce((n,x)=>n+x[key],0);
  print(profile,seed,entryGap,rooms,entry,street,corner,blank.length,total('entryWindows'),total('streetWindows'),
   windows[0].id,Math.min(...windows.map(o=>o.gap)).toFixed(4));
 }
}

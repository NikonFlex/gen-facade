import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {geometryOnly,Constraint} from './core.mjs';
const lib=JSON.parse(readFileSync(new URL('./library.json',import.meta.url)));
const sites=[
 ['rear','bar',2,6,5],['side','bar',1,4,4],
 ['skew','cut',2,1.95,2.5],['court','court',4,2.4,4],
 ['bay','bay',4,1.32,2],['bay-wide','bay',4,1.54,2],['extension','bar',5,3,4]
];
const wing={wall:1,from:1,to:7,depth:3,floors:2,roof:'flat',rise:0};
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-7,a+' vs '+b);
function verify(h){
 const d=h.decks.at(-1),w=h.walls[d.wall];
 const doors=w.openings.filter(o=>o.kind==='exit'&&o.b===d.base);
 assert.equal(doors.length,1);
 close(doors[0].u,d.u);
 const parts=h.platforms.filter(b=>b.deck===d.id);
 const slab=parts.find(b=>b.part==='slab');
 close(slab.center[1]+slab.size[1]/2,d.base);
 close(h.metrics.decks.at(-1).area,slab.size[0]*slab.size[2]);
 assert.equal(parts.filter(p=>p.part==='cover').length,Number(d.cover));
 const supports=parts.filter(p=>p.part==='support');
 assert.equal(supports.length,d.floor===1?4:0);
 for(const p of supports)close(p.center[1]-p.size[1]/2,-h.c.base+h.c.grade*Math.min(0,p.center[2])/100);
 const settings={...h.c,roles:h.brief.roles,fixed:h.walls.map(edge=>edge.openings)};
 const copy=geometryOnly(lib,settings);
 assert.deepEqual(copy.walls,h.walls);
 assert.deepEqual(copy.metrics,h.metrics);
 assert.deepEqual(copy.platforms,h.platforms);
}
console.log('site\tfloor\tcover\tn\tpassed\tfirst_rejection');
for(const [site,plan,wall,u,span] of sites)for(const floor of [1,2,3])for(const cover of [false,true]){
 let n=0,passed=0;
 const rejected={};
 for(const grade of [-4,0,14])for(const profile of Object.keys(lib.profiles))for(const seed of [0,31]){
  const decks=[{wall,u,span,projection:2,floor,cover}],wings=site==='extension'?[wing]:[];
  let h;
  n++;
  try{h=geometryOnly(lib,{plan,width:site==='bay-wide'?14:12,deck:'none',grade,profile,seed,decks,wings,floors:3,base:.52})}
  catch(e){
   if(!(e instanceof Constraint))throw e;
   rejected[e.message]=(rejected[e.message]??0)+1;
   continue;
  }
  verify(h);passed++;
 }
 console.log([site,floor,+cover,n,passed,JSON.stringify(rejected)].join('\t'));
}

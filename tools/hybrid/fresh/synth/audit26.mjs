import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {Constraint,generate,roofTriangles,sheet,wallImage} from './core.mjs';

const [data,three]=process.argv.slice(2);
const T=await import(three+'/three.module.js');
const read=name=>JSON.parse(readFileSync(data+'/'+name+'.json'));
const lib=read('catalog');
const base={plan:'bar',width:12,depth:9,grade:0,deck:'none',roof:'flat',floors:2};
const rect=(x,y,w,d)=>[[x,y],[x+w,y],[x+w,y+d],[x,y+d]];
const shift=rect(2,0,12,9);
const wing={wall:1,from:2,to:6,depth:3,floors:1,roof:'flat',rise:0};
const build=options=>generate(lib,{...base,...options});
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-7,x+' != '+y);
function horizontal(triangles,height){
 return triangles.reduce((sum,t)=>{
  if(t.some(p=>p[1]!==height))return sum;
  const [[x,,y],[a,,b],[u,,v]]=t;
  return sum+Math.abs((a-x)*(v-y)-(b-y)*(u-x))/2;
 },0);
}
function verify(options,step,overhang){
 const h=build(options),[a,b]=h.storeys;
 near(h.interface26.step,step);
 near(h.interface26.overhang,overhang);
 near(a.area-step,b.area-overhang);
 const triangles=roofTriangles(h,T);
 near(horizontal(triangles,h.c.level),step+overhang);
 if(h.c.roof==='flat')near(horizontal(triangles,h.eaves),b.area);
 for(const w of h.walls){
  assert.ok(w.openings.every(o=>o.b>=Math.max(...w.ground)&&o.t<=Math.min(...w.top.map(p=>p[1]))));
  assert.doesNotMatch(wallImage(h,w),/NaN|undefined|Infinity/);
 }
 assert.equal(h.metrics.boundaries[1].length,b.pts.length);
 assert.equal(sheet(h).match(/data-plan26=/g)?.length,2);
 assert.equal(sheet(h).match(/data-opening26=/g)?.length,h.walls.flatMap(w=>w.openings).length);
 assert.doesNotMatch(sheet(h),/NaN|undefined|Infinity/);
 assert.equal(JSON.stringify(generate(lib,JSON.parse(JSON.stringify(h.c)))),JSON.stringify(h));
 const fixed=h.walls.map(w=>w.openings);
 assert.deepEqual(build({...options,fixed}).walls.map(w=>w.openings),fixed);
 return h;
}
const h=verify({upper:shift},18,18);
assert.equal(h.extent.right,14);
assert.equal(h.walls.length,8);
near(h.metrics.envelopeArea,84*h.c.level);
assert.ok(h.walls.slice(4).some(w=>w.openings.length));
verify({upper:rect(1,1,10,7)},38,0);
verify({upper:[[0,0],[12,0],[12,2],[14,3],[14,5],[12,6],[12,9],[0,9]]},0,6);
verify({upper:rect(0,0,12,9),wings:[wing]},12,0);
verify({upper:rect(0,0,12,9),points:[[0,0],[1,0],[1,1],[2/3,1],[2/3,2/3],[1/3,2/3],[1/3,1],[0,1]]},0,12);
for(const roof of ['shed','hip','gable'])verify({upper:shift,roof},18,18);
for(const upper of [rect(12,0,12,9),rect(13,0,12,9),[[0,0],[9,9],[0,9],[9,0]],[],[[0,0],[0,9],[12,0]]])
 assert.throws(()=>build({upper}),Constraint);
assert.throws(()=>build({upper:shift,floors:1}),Constraint);
const fixed=h.walls.map(w=>structuredClone(w.openings));
fixed[4]=[{kind:'window',u:4,b:1,t:2,width:1,panes:1}];
assert.throws(()=>build({upper:shift,fixed}),/этаж/);
const joined=build({upper:shift,wings:[wing]});
const locked=joined.walls.map(w=>w.openings);
locked[1]=fixed[4];
assert.throws(()=>build({upper:shift,wings:[wing],fixed:locked}),/примыкание/);
let both=0;
for(const plan in lib.plans)for(const {points} of Object.values(lib.plans)){
 const upper=points.map(([x,y])=>[12*x,9*y]);
 const house=build({plan,upper});
 const {step,overhang,overlap}=house.interface26;
 near(overlap+step,house.storeys[0].area);
 near(overlap+overhang,house.storeys[1].area);
 near(horizontal(roofTriangles(house,T),house.c.level),step+overhang);
 if(step>0&&overhang>0)both++;
}
assert.equal(both,12);
const cards=read('houses').cards;
for(const card of cards)generate(lib,card.input);
console.log('gf26 OK, legacy cards:',cards.length);

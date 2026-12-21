import test from 'node:test';
import assert from 'node:assert/strict';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {build,ids} from '../tools/hybrid/fresh/synth/garden21.mjs';

const site={gate:6,depth:8,width:1,gateWidth:1.6};
const house=(options={})=>geometryOnly(lib,{site,...options});
const draw=(h,id,opts)=>build(h,h.walls[0],id,opts);
const paving=id=>id>=160&&id<=165;
const eps=1e-8;
function bounds({points,z,depth}){
 const x=points.map(p=>p[0]),y=points.map(p=>p[1]);
 return [Math.min(...x),z,Math.max(...x),z+depth,Math.min(...y),Math.max(...y)];
}
function overlap([a,b,c,d],[x,z,u,v]){
 return a<u-eps&&c>x+eps&&b<v-eps&&d>z+eps;
}
function validate(h,parts){
 assert.ok(parts.length>1);
 const boxes=[];
 for(const p of parts){
  assert.match(p.color,/^#[0-9a-f]{6}$/i);
  assert.ok(p.depth>0&&p.z>=0&&p.points.length>=3);
  assert.equal(new Set(p.points.map(String)).size,p.points.length);
  for(const [i,[x,y]] of p.points.entries()){
   const [u,v]=p.points[(i+1)%p.points.length], [a,b]=p.points[(i+2)%p.points.length];
   assert.ok((u-x)*(b-v)-(v-y)*(a-u)>eps,'выпуклый контур против часовой стрелки');
  }
  const box=bounds(p),[x,,u,v,y,t]=box;
  assert.ok(x>=0&&u<=h.c.width&&v<=site.depth+eps&&y>=-h.c.base-eps);
  assert.ok(!boxes.some(b=>overlap(box,b)&&y<b[5]-eps&&t>b[4]+eps),'внутреннее пересечение');
  boxes.push(box);
 }
 return boxes;
}

test('149–174 · полный список и разные формы даже при одном цвете',()=>{
 assert.deepEqual(ids,Array.from({length:26},(_,i)=>149+i));
 const h=house();
 const shapes=ids.map(id=>JSON.stringify(draw(h,id,{color:'#ac2468'})));
 assert.equal(new Set(shapes).size,26);
});
for(let id=149;id<=174;id++)test('gf#835 · '+id,()=>{
 const h=house(),before=JSON.stringify(h);
 const original=draw(h,id);
 for(const scale of [.75,1,1.25]){
  const opts={scale,color:'#aabbcc',material:null};
  const parts=draw(h,id,opts);
  assert.deepEqual(draw(h,id,opts),parts);
  assert.ok(parts.every(p=>p.color===opts.color));
  const boxes=validate(h,parts);
  for(const b of boxes){
   assert.ok(!overlap(b,[3.45,0,8.55,1.84])&&!overlap(b,[5,1.8,7,2.4]));
   if(paving(id))assert.ok(b[0]>=5.5-eps&&b[2]<=6.5+eps&&b[1]>=2.4-eps);
   else assert.ok(!overlap(b,[5.5,2.4,6.5,8]),'свободный проход');
  }
 }
 assert.notDeepEqual(draw(h,id,{scale:.75}),original);
 assert.deepEqual(build(h,h.walls[1],id,{}),[]);
 assert.equal(JSON.stringify(h),before);
});

test('fixed, keep, повтор без site и с уклоном',()=>{
 const h=house(),fixed=h.walls.map(w=>w.openings);
 for(const options of [{fixed},{keep:[{wall:0,openings:fixed[0]}]}]){
  const locked=house(options),before=JSON.stringify(locked);
  for(const id of ids)assert.deepEqual(draw(locked,id),draw(h,id));
  assert.equal(JSON.stringify(locked),before);
 }
 for(const grade of [-4,0,12]){
  const a=house({site:null,grade});
  for(const id of ids)validate(a,draw(a,id));
 }
});
test('обход препятствия на сложном плане, отрицательные случаи',()=>{
 const obstacle=[5,4,7,5,3];
 for(const mode of ['short','square']){
  const h=house({site:{...site,mode,gate:3,obstacles:[obstacle]}});
  for(const id of ids){
   const parts=draw(h,id);
   if(paving(id))assert.ok(parts.length>5);
   for(const p of parts)assert.ok(!overlap(bounds(p),obstacle));
  }
 }
 assert.deepEqual(draw(house(),175),[]);
 assert.deepEqual(build({},null,151,{}),[]);
 const small=house({site:{...site,depth:3.6}});
 for(const id of [170,171])assert.deepEqual(draw(small,id),[]);
});

test('граница с соседом, стойки существующей калитки и створки у въезда',()=>{
 const plot={front:0,bounds:[-3,-8,15,12],streets:{front:[0]}};
 const h=house({plot,neighbours:[{id:'house',bounds:[0,-12,12,-8.2],top:6}]});
 assert.equal(h.metrics.neighbours.volumes.length,1);
 for(const id of ids){
  const boxes=validate(h,draw(h,id));
  for(const b of boxes){
   assert.ok(!overlap(b,[0,8.2,12,12]));
   for(const a of [5.1,6.8])assert.ok(!overlap(b,[a,8,a+.1,8.1]));
  }
 }
 const [slab]=draw(h,171).map(bounds);
 for(const p of draw(h,170))assert.ok(!overlap(bounds(p),slab));
 for(const p of draw(h,169))assert.ok(!overlap(bounds(p),[5.2,2.4,6.8,8]));
});

function contains(poly,[x,z]){
 return poly.every(([a,b],i)=>{
  const [c,d]=poly[(i+1)%poly.length];
  return (c-a)*(z-b)-(d-b)*(x-a)>=-eps;
 });
}
test('штатный обход · каждая плитка в границах одного или нескольких участков пути',()=>{
 const h=geometryOnly(lib,lib.siteExample);
 const {paving:areas,site:{obstacles}}=h.metrics.approach;
 for(const id of ids){
  const parts=draw(h,id);
  if([169,170,171].includes(id)){
   assert.deepEqual(parts,[]);
   continue;
  }
  assert.ok(parts.length>0);
  for(const p of parts){
   const b=bounds(p);
   assert.ok(!obstacles.some(o=>overlap(b,o)));
   if(!paving(id))continue;
   for(const x of [b[0],b[2]])for(const z of [b[1],b[3]]){
    assert.ok(areas.some(poly=>contains(poly,[x,z])));
   }
  }
 }
});

test('цвет роли, материал грунта, отказ при недопустимых настройках',()=>{
 const h=house();
 h.colors={trim:'#aa3311'};
 assert.ok(draw(h,166).some(p=>p.color===h.colors.trim));
 const colors=['sand','soil'].map(material=>draw(h,150,{material})[0].color);
 assert.notEqual(...colors);
 for(const opts of [{scale:-1},{scale:Infinity},{color:'red'},null])assert.deepEqual(draw(h,151,opts),[]);
});

test('дополнительная терраса и занятые полосы по сторонам пути',()=>{
 const decks=[{wall:0,floor:1,u:2,span:3,projection:3,cover:true}];
 const h=house({plan:'bar',deck:'none',decks});
 for(const id of ids){
  const parts=draw(h,id);
  assert.ok(parts.length>0);
  for(const p of parts)assert.ok(!overlap(bounds(p),[.5,0,3.5,3]));
 }
 const obstacles=[[0,2.5,5.48,7.9,1],[6.52,2.5,12,7.9,1]];
 const crowded=house({site:{...site,obstacles}});
 for(const id of [151,152,153,154,155,156,158,166,167,168,169,170,171]){
  assert.deepEqual(draw(crowded,id),[]);
 }
 for(const id of ids.filter(paving))assert.ok(draw(crowded,id).length);
});

import {test,assert,lib,geometryOnly,separates} from './gf21-fixtures.mjs';
import {build,ids} from '../tools/hybrid/fresh/synth/trim21.mjs';

const base={plan:'bar',deck:'none',profile:'narrow'};
const house=geometryOnly(lib,base);
const fixed=house.walls.map(({openings})=>openings);
const expected=Array.from({length:22},(_,i)=>37+i);
const eps=1e-8;
const windowAt=(u,extra={})=>({kind:'window',u,width:1,b:.5,t:2.55,panes:1,...extra});
function side(row,options={}){
 return geometryOnly(lib,{...base,fixed:fixed.map((v,i)=>i===1?row:v),...options});
}
const onSide=(h,id,opts)=>build(h,h.walls[1],id,opts);
const area=p=>p.points.reduce((a,[x,y],i,pts)=>{
 const [u,v]=pts[(i+1)%pts.length];
 return a+(x*v-y*u)/2;
},0);
function intersects(a,b){
 if(a.z+a.depth<=b.z+eps||b.z+b.depth<=a.z+eps)return false;
 return !separates(a.points,b.points)&&!separates(b.points,a.points);
}
function original(h,w){
 return h.metrics.details[w.index].items.flatMap(d=>d.parts.map(({x,y,width:a,height:b,depth})=>({
  points:[[x,y],[x+a,y],[x+a,y+b],[x,y+b]],z:0,depth
 })));
}
function verify(h,w,parts){
 const seen=original(h,w);
 for(const p of parts){
  assert.equal(w.openings[p.opening]?.kind,'window');
  assert.match(p.color,/^#[a-f0-9]{6}$/i);
  assert.ok(p.z>=0&&p.depth>0&&Number.isFinite(p.z+p.depth));
  assert.ok(area(p)>eps);
  assert.equal(new Set(p.points.map(String)).size,p.points.length);
  p.points.forEach(([x,y],i,a)=>{
   assert.ok(x>=-eps&&x<=w.length+eps&&y>=0&&y<h.eaves);
   const [u,v]=a[(i+1)%a.length];
   assert.ok(a.every(([s,t])=>(u-x)*(t-y)-(v-y)*(s-x)>=-eps));
  });
  const hit=seen.find(q=>intersects(p,q));
  assert.ok(!hit,JSON.stringify({p,hit}));
  seen.push(p);
 }
}
test('gf829 · every registered variant has distinct geometry and a counterexample',()=>{
 assert.deepEqual(ids,expected);
 const empty=side([]),shapes=new Set();
 for(const id of expected){
  assert.deepEqual(onSide(empty,id),[]);
  const parts=build(house,house.walls[0],id);
  assert.ok(parts.length,'missing '+id);
  shapes.add(JSON.stringify(parts.map(p=>[p.points,p.z,p.depth])));
 }
 assert.equal(shapes.size,expected.length);
});
for(const id of expected)test('gf829 · '+id+' · fixed, keep, volume, scale and colour',()=>{
 const h=geometryOnly(lib,{...base,fixed}),w=h.walls[0],snapshot=structuredClone(h);
 const kept=geometryOnly(lib,{...base,keep:[{wall:0,openings:fixed[0]}]});
 const a=build(h,w,id);
 assert.ok(a.length);
 assert.deepEqual(build(kept,kept.walls[0],id),a);
 assert.deepEqual(build(h,w,id,{scale:1,color:null,material:null}),a);
 verify(h,w,a);
 for(const scale of [.75,1.25]){
  const parts=build(h,w,id,{scale,color:'#Ab1234'});
  assert.ok(parts.length&&parts.every(p=>p.color==='#Ab1234'));
  assert.notDeepEqual(parts.map(p=>p.points),a.map(p=>p.points));
  verify(h,w,parts);
 }
 assert.deepEqual(h,snapshot);
});
test('gf829 · both shutters or neither, independent of order and operability',()=>{
 const row=[.96,2.4,3.8,6].map(u=>windowAt(u));
 for(const list of [row,row.toReversed()]){
  const h=side(list,{operable:{preset:'swing'}}),before=structuredClone(h.metrics.operable);
  for(const id of [45,46,47,48]){
   const parts=onSide(h,id);
   assert.deepEqual([...new Set(parts.map(p=>list[p.opening].u))],[6]);
   assert.ok(parts.every(p=>p.points.every(([x])=>Math.abs(x-6)>=.5-eps)));
   verify(h,h.walls[1],parts);
  }
  assert.deepEqual(h.metrics.operable,before);
 }
});
test('gf829 · reject overlap with crown, slab, canopy, existing grid and narrow glass',()=>{
 const high=side([windowAt(3,{t:2.86})],{casing:'crown'});
 for(const id of [37,38,39,40,41,56,58])assert.deepEqual(onSide(high,id),[]);
 const low=side([windowAt(3,{b:.12})]);
 assert.deepEqual(onSide(low,54),[]);
 const tiny=side([windowAt(3,{width:.4,t:.9})]);
 for(const id of [49,50,51,52,53])assert.deepEqual(onSide(tiny,id),[]);
 const cover=geometryOnly(lib,{...base,deck:'terrace',span:8,canopy:true,level:3});
 assert.ok(build(cover,cover.walls[0],39).every(p=>cover.walls[0].openings[p.opening].b>=3));
 assert.deepEqual(onSide(side([windowAt(3,{panes:2})]),52),[]);
});
test('gf829 · net glass remains positive, bars lie within actual cells',()=>{
 const h=side([windowAt(3)]),item=h.metrics.details[1].items[0],before=item.glass;
 for(const id of [49,50,51,52,53]){
  const parts=onSide(h,id);
  const loss=parts.reduce((sum,p)=>sum+area(p),0);
  assert.ok(loss>0&&loss<before*.4);
  assert.ok(parts.every(p=>item.cells.some(c=>p.points.every(([x,y])=>
   x>=c.x-eps&&x<=c.x+c.width+eps&&y>=c.y-eps&&y<=c.y+c.height+eps))));
  assert.equal(item.glass,before);
 }
});
test('gf829 · two perpendicular awnings cannot occupy the same courtyard corner',()=>{
 const config={...base,plan:'wing'};
 const rows=geometryOnly(lib,config).walls.map(w=>w.openings);
 rows[2]=[windowAt(6.2)];
 rows[3]=[windowAt(1)];
 const h=geometryOnly(lib,{...config,fixed:rows});
 for(const w of h.walls.slice(2,4)){
  assert.ok(build(h,w,37).length);
  assert.deepEqual(build(h,w,56),[]);
 }
});
test('gf829 · obstructions above a wing, floor, non-window, shape and grid limits',()=>{
 const wing={wall:1,from:1,to:7,depth:4,floors:1,roof:'flat',rise:0};
 const h=geometryOnly(lib,{...base,wings:[wing]});
 const rows=h.walls.map(w=>w.openings);
 rows[1]=[windowAt(4,{b:3.43,t:5.7})];
 const fixedWing=geometryOnly(lib,{...base,wings:[wing],fixed:rows});
 assert.ok(onSide(fixedWing,42).length);
 assert.deepEqual(onSide(fixedWing,54),[]);
 const arch=side([windowAt(2,{shape:'arch'})]);
 for(const id of ids)assert.deepEqual(onSide(arch,id),[]);
 const halves=side([windowAt(2)],{grid:'half'});
 for(const id of [49,50,51,52,53])assert.deepEqual(onSide(halves,id),[]);
 const ground=side([windowAt(3)]);
 assert.deepEqual(onSide(ground,55),[]);
 const plain={...ground,colors:{trim:'#aabbcc'}};
 assert.ok(onSide(plain,37).every(p=>p.color===plain.colors.trim));
 for(const opts of [{scale:0},{scale:NaN},{color:'bogus'}])assert.deepEqual(onSide(plain,37,opts),[]);
 assert.deepEqual(onSide(plain,36),[]);
});
test('gf829 · relief distinguishes profiles, arch, slope, open guard and roller',()=>{
 const h=side([windowAt(3)]),get=id=>onSide(h,id);
 const last=id=>get(id).at(-1);
 assert.equal(get(37).length,3);
 assert.ok(get(38).length>3);
 assert.equal(last(39).points.length,3);
 assert.ok(last(40).points.length>10);
 assert.ok(get(41).every(p=>p.points.every(([,y])=>y>=2.55)));
 assert.ok(last(42).depth>last(44).depth);
 assert.ok(get(56).some(p=>p.points[2][1]!==p.points[3][1]));
 assert.ok(get(45).some(p=>p.z>0));
 assert.ok(get(46).length>get(47).length);
 assert.ok(get(47).every(p=>p.points[2][1]-p.points[0][1]>2));
 assert.equal(get(48).filter(p=>p.points[2][0]!==p.points[1][0]).length,2);
 assert.equal(get(49).length,5);
 assert.equal(get(50).length,3);
 assert.equal(get(51).length,8);
 assert.equal(get(52).filter(p=>p.points.length===5).length,3);
 assert.equal(get(53).length,2);
 assert.ok(get(54).every(p=>p.points.every(([,y])=>y<.45)));
 const upper=side([windowAt(3,{b:3.58,t:5.7})]);
 assert.ok(onSide(upper,55).some(p=>p.z>.13&&p.points[2][1]-p.points[0][1]>.8));
 assert.ok(get(57).filter(p=>p.z>0).length>=8);
 assert.ok(last(58).points[0][1]>1.5&&last(58).points[0][1]<2.55);
});
test('gf829 · five plans with base trim and different profiles',()=>{
 const cases=[{}, {...base,casing:'board'}, {plan:'court',casing:'crown',grid:'half'},
  {plan:'wing',profile:'wide'}, {plan:'bay',profile:'band'}];
 for(const input of cases){
  const h=geometryOnly(lib,input),before=structuredClone(h);
  for(const w of h.walls)for(const id of ids){
   verify(h,w,build(h,w,id,{scale:1.25}));
  }
  assert.deepEqual(h,before);
 }
});

const near=(x,y)=>assert.ok(Math.abs(x-y)<eps,x+' ≠ '+y);
test('43 · уклон наружу, стык с полкой и ошибка по всему выносу до 6 мм',()=>{
 const h=side([windowAt(3)]),item=h.metrics.details[1].items[0];
 const sill=item.parts.find(p=>p.layer==='sill');
 for(const scale of [.75,1,1.25]){
  const steps=onSide(h,43,{scale}),run=.096*scale,fall=.049*scale;
  assert.ok(steps.length>=8);
  verify(h,h.walls[1],steps);
  near(steps[0].z,sill.depth);
  near(steps[0].points[2][1],item.inner.b);
  near(steps.at(-1).points[2][1],item.inner.b-fall);
  near(steps.at(-1).z+steps.at(-1).depth,sill.depth+run);
  for(const [i,p] of steps.entries()){
   if(i){
    near(p.z,steps[i-1].z+steps[i-1].depth);
    assert.ok(p.z>steps[i-1].z&&p.points[2][1]<steps[i-1].points[2][1]);
   }
   for(const z of [p.z,p.z+p.depth]){
    const target=item.inner.b-fall*(z-sill.depth)/run;
    for(const [,y] of p.points.slice(2))assert.ok(Math.abs(y-target)<=.006+eps);
   }
   near(p.points[0][1],item.inner.b-.1*scale);
  }
 }
});

test('56 · два непрерывных ската, стыки конька, короба и свеса без проникновения',()=>{
 for(const casing of ['plain','board','crown'])for(const scale of [.75,1,1.25]){
  const h=side([windowAt(3)],{casing}),d=h.metrics.details[1].items[0];
  const parts=onSide(h,56,{scale}),[back,left,right,lipL,lipR]=parts;
  assert.equal(parts.length,5);
  verify(h,h.walls[1],parts);
  const x=d.outer.u,a=d.outer.width/2+.08*scale,y=d.outer.t;
  near(back.z,0);
  near(back.points[0][1],y);
  near(back.points[2][1],y+.1*scale);
  assert.ok(back.depth>=Math.max(...d.parts.filter(p=>p.layer!=='sill').map(p=>p.depth))+.01-eps);
  for(const [p,q,sign] of [[left,lipL,-1],[right,lipR,1]]){
   near(p.z,back.depth);
   near(p.z+p.depth,q.z);
   near(q.z+q.depth,.714*scale);
   near(q.depth,.042*scale);
   for(const [part,thickness] of [[p,.035],[q,.13]]){
    const peak=y+.08*scale,edge=y-.16*scale;
    const heights=sign<0?[edge,peak]:[peak,edge];
    for(const i of [0,1]){
     near(part.points[i][0],x+a*(sign<0?i-1:i));
     near(part.points[3-i][0],part.points[i][0]);
     near(part.points[3-i][1],heights[i]);
     near(part.points[i][1],heights[i]-thickness*scale);
    }
   }
  }
 }
});

test('43, 56 · граничный вынос по высоте и глубокая верхняя доска на закреплённом окне',()=>{
 const scale=1.25;
 for(const delta of [0,5e-9,2e-8]){
  const h=side([windowAt(3,{b:.125-delta,t:2.795+delta})],{casing:'crown'});
  for(const id of [43,56])assert.equal(onSide(h,id,{scale}).length>0,delta<=eps);
 }
 const custom=structuredClone(lib);
 custom.casings.crown.depth=.4;
 const openings=[windowAt(3)];
 const input={...base,casing:'crown',keep:[{wall:1,openings}]};
 const h=geometryOnly(custom,input),parts=onSide(h,56,{scale:.75});
 assert.equal(parts.length,5);
 verify(h,h.walls[1],parts);
 near(parts[1].z,.41);
 assert.deepEqual(h.walls[1].openings,openings);
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {ids,linkDecks} from '../tools/hybrid/fresh/synth/links21.mjs';

const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const base={plan:'bar',grade:0,deck:'none',width:16,depth:10};
const deck=(wall,u,floor=2,projection=1.6)=>({wall,u,span:3,projection,floor});
const corner=[deck(1,7),deck(2,3,2,1.3)];
const flight=[deck(2,3,1),deck(2,12)];
const door=(u,b,kind='exit')=>({u,kind,width:1.22,b,t:b+2.42,panes:1});
const screen={deck:1,side:'right',near:0,far:1,height:1.5,inset:.2,thickness:.08};
function house(decks,extra={},windows=[]){
 const fixed=[[door(16*(extra.entryAt??.5),0,'entry')],[],[],[]];
 for(const d of decks)fixed[d.wall].push(door(d.u,(d.floor-1)*3.2));
 fixed[2].push(...windows);
 return geometryOnly(lib,{...base,decks,fixed,...extra});
}
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-8,`${x} != ${y}`);
const min=p=>Math.min(...p.points.map(q=>q[0]));
const max=p=>Math.max(...p.points.map(q=>q[0]));
const top=p=>Math.max(...p.points.map(q=>q[1]));
const bottom=p=>Math.min(...p.points.map(q=>q[1]));
function checked(h,id,indices=[1,2]){
 const before=JSON.stringify(h),opts={scale:1,color:'#234567',material:null};
 const parts=linkDecks(h,id,opts);
 assert.deepEqual(parts,linkDecks(h,id,opts));
 assert.equal(JSON.stringify(h),before);
 assert.deepEqual(new Set(parts.map(p=>p.replacesRail)),new Set(indices));
 for(const p of parts){
  assert.equal(p.wall,h.decks[p.replacesRail].wall);
  assert.equal(p.color,opts.color);
  assert.ok(p.z>=0&&p.depth>0&&Number.isFinite(p.z+p.depth));
  assert.equal(new Set(p.points.map(String)).size,4);
  for(const [i,[x,y]] of p.points.entries()){
   const [u,v]=p.points[(i+1)%4],[a,b]=p.points[(i+2)%4];
   assert.ok(Number.isFinite(x+y)&&(u-x)*(b-v)>(v-y)*(a-u));
  }
 }
 return parts;
}

test('106 · две плиты заполняют угол один раз, поручни сходятся без перегородки',()=>{
 assert.deepEqual(ids,[106,108]);
 const h=house(corner),parts=checked(h,106),y=h.c.level;
 const slabs=parts.filter(p=>top(p)===y);
 assert.equal(slabs.length,2);
 const a=slabs.find(p=>p.wall===1),b=slabs.find(p=>p.wall===2);
 near(min(a),8.5); near(max(a),11.3); near(a.depth,1.6);
 near(min(b),0); near(max(b),1.5); near(b.depth,1.3);
 for(const p of slabs){near(p.z,0);near(bottom(p),y-h.r.slab)}
 const rails=parts.filter(p=>bottom(p)>y);
 assert.equal(rails.length,4);
 const front=rails.filter(p=>max(p)-min(p)>1).sort((a,b)=>a.wall-b.wall);
 near(max(front[0]),11.3);near(min(front[1]),-front[0].z);
 for(const p of parts.filter(p=>bottom(p)>=y&&p.z<1))
  assert.ok(p.wall===1?max(p)<5.6:min(p)>4.4);
 assert.deepEqual(linkDecks(h,108),[]);
});

for(const reverse of [false,true])test('108 · ступени и непрерывные поручни, обратный подъём '+reverse,()=>{
 const h=house(reverse?[deck(2,12,1),deck(2,3)]:flight);
 const parts=checked(h,108);
 const steps=parts.filter(p=>p.depth===1.6&&min(p)>=4.5&&max(p)<=10.5)
  .sort((a,b)=>top(a)-top(b));
 assert.equal(steps.length,20);
 for(const [i,p] of steps.entries()){
  near(top(p),(i+1)*.16);
  near(min(p),4.5+.3*(reverse?19-i:i));
  near(max(p)-min(p),.3);
 }
 const rails=parts.filter(p=>max(p)-min(p)>5);
 assert.equal(rails.length,2);
 for(const p of rails){
  near(min(p),4.5);near(max(p),10.5);
  near(top(p)-bottom(p),3.2+p.depth);
  assert.equal(p.points[0][1]>p.points[1][1],reverse);
 }
 assert.ok(rails.some(p=>p.z===0)&&rails.some(p=>p.z+p.depth===1.6));
 assert.equal(parts.filter(p=>p.depth>1&&max(p)-min(p)<.1).length,2);
});

test('108 · у главного входа свободны все два метра подхода',()=>{
 const h=house([deck(0,12)],{deck:'terrace',span:3,projection:1.6,entryAt:3/16});
 const parts=checked(h,108,[0,1]);
 assert.ok(parts.every(p=>max(p)<=2||min(p)>=4));
});

test('Полный отказ при конфликте, без частичной замены',()=>{
 for(const [id,decks] of [[106,corner],[108,flight]]){
  assert.deepEqual(linkDecks(house([]),id),[]);
  assert.deepEqual(linkDecks(house(decks.slice(0,1)),id),[]);
  assert.deepEqual(linkDecks(house(decks,{screens:[screen]}),id),[]);
  assert.deepEqual(linkDecks(house([{...decks[0],cover:true},decks[1]]),id),[]);
 }
 const win={kind:'window',u:7,width:1.4,b:.6,t:2.4,panes:2};
 assert.deepEqual(linkDecks(house(flight,{},[win]),108),[]);
 assert.deepEqual(linkDecks(house([...flight,deck(2,7)]),108),[]);
 assert.deepEqual(linkDecks(house([flight[0],deck(2,8)]),108),[]);
 assert.deepEqual(linkDecks(house([flight[0],deck(2,12,2,2)]),108),[]);
 assert.deepEqual(linkDecks(house(corner),107),[]);
});

test('108 · новый торец у входа не должен пересекать подоконник',()=>{
 const h=geometryOnly(lib,{...base,deck:'terrace',span:3,projection:1.6,entryAt:3/16,
  decks:[deck(0,12)],fixed:[[door(3,0,'entry'),door(12,3.2),
   {kind:'window',u:1.4,width:1,b:.6,t:2.4,panes:2}],[],[],[]]});
 assert.equal(linkDecks(h,108).length,0);
});

test('106 · каждый угол, включая стык последней стены с первой, с автоматическими окнами',()=>{
 for(let i=0;i<4;i++){
  const j=(i+1)%4;
  const decks=[deck(i,i%2?7:13),deck(j,3)].filter(d=>d.wall!==0);
  const h=geometryOnly(lib,{...base,decks,deck:decks.length===1?'balcony':'none'});
  const parts=checked(h,106);
  assert.deepEqual(new Set(parts.map(p=>p.wall)),new Set([i,j]));
  const scaled=linkDecks(h,106,{scale:1.25});
  assert.ok(scaled.every(p=>/^#[a-f0-9]{6}$/i.test(p.color)));
  assert.ok(scaled.some((p,k)=>p.depth!==parts[k].depth));
  assert.deepEqual(linkDecks(h,106,{scale:0}),[]);
 }
});

// For an orthogonal corner each part is a box. Compare in plan coordinates
// independently of the generator, including the two retained slabs.
function worldBox(h,p){
 const {start:[x,z],end,length}=h.walls[p.wall];
 const dx=(end[0]-x)/length,dz=(end[1]-z)/length;
 const points=p.points.flatMap(([u,y])=>[p.z,p.z+p.depth].map(v=>
  [x+dx*u+dz*v,y,z+dz*u-dx*v]));
 return [0,1,2].map(i=>{
  const a=points.map(q=>q[i]);
  return [Math.min(...a),Math.max(...a)];
 });
}
const separate=([a,b],[c,d])=>b<=c+1e-8||d<=a+1e-8;
function disjoint(parts,predicate){
 for(const [i,p] of parts.entries())for(let j=0;j<i;j++)
  assert.ok(predicate(p,parts[j]),'Объёмное пересечение '+i+' и '+j);
}
test('106 · в плане нет объёмных наложений между стенами и на стыках с плитами',()=>{
 const h=geometryOnly(lib,{...base,decks:corner});
 const boxes=linkDecks(h,106).map(p=>worldBox(h,p));
 assert.ok(boxes.length>2);
 for(const d of h.decks.slice(1)){
  const [x,z]=d.pts[0],[u,v]=d.pts[2];
  boxes.push([[Math.min(x,u),Math.max(x,u)],[d.base-h.r.slab,d.base],[Math.min(z,v),Math.max(z,v)]]);
 }
 disjoint(boxes,(a,b)=>a.some((r,i)=>separate(r,b[i])));
});

function noIntersection(a,b){
 if(separate([a.z,a.z+a.depth],[b.z,b.z+b.depth]))return true;
 if(separate([min(a),max(a)],[min(b),max(b)]))return true;
 return [a,b].some(p=>p.points.some(([x,y],i)=>{
  const [u,v]=p.points[(i+1)%p.points.length];
  const project=q=>{
   const values=q.points.map(([s,t])=>s*(v-y)-t*(u-x));
   return [Math.min(...values),Math.max(...values)];
  };
  return separate(project(a),project(b));
 }));
}
test('108 · ступени, стойки и поручни касаются без объёмного наложения',()=>{
 const h=house(flight);
 for(const scale of [.5,1,2]){
  const parts=linkDecks(h,108,{scale});
  assert.ok(parts.length>20);
  disjoint(parts,noIntersection);
 }
});

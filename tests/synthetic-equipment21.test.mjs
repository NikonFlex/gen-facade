import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {build,ids} from '../tools/hybrid/fresh/synth/equipment21.mjs';

const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const house=overrides=>geometryOnly(lib,{...lib.defaults,...overrides});
const entry={kind:'entry',u:6,width:1.22,b:0,t:2.42,panes:1};
const drive={deck:'none',grade:0,site:{gate:3.3,gateWidth:6,width:1,depth:8},
 keep:[{wall:0,openings:[entry]}]};
const bare={keep:[{wall:1,openings:[]}]};
const mounted=[177,178,179,180,181,182,183];
const eps=1e-8;
const range=xs=>[Math.min(...xs),Math.max(...xs)];
const span=(a,b)=>Math.min(a[1],b[1])-Math.max(a[0],b[0]);
const bounds=p=>[range(p.points.map(q=>q[0])),range(p.points.map(q=>q[1])),[p.z,p.z+p.depth]];

function validate(p,w){
 assert.match(p.color,/^#[a-fA-F0-9]{6}$/);
 assert.ok(p.z>=0&&p.depth>0&&Number.isFinite(p.z+p.depth));
 assert.equal(p.opening,undefined);
 const a=p.points;
 assert.ok(a.length>=3);
 for(const [i,[x,y]] of a.entries()){
  assert.ok(x>=w.margins[0]&&x<=w.length-w.margins[1]&&Number.isFinite(y));
  const [u,v]=a[(i+1)%a.length];
  // Every other vertex lies strictly to the left of every directed edge.
  for(const [j,[s,t]] of a.entries())if(j!==i&&j!==(i+1)%a.length)
   assert.ok((u-x)*(t-y)-(v-y)*(s-x)>eps);
 }
}

function inspect(parts,w){
 assert.ok(parts.length>=3);
 assert.ok(parts.some(p=>p.z===0));
 const boxes=parts.map(bounds);
 for(const [i,p] of parts.entries()){
  validate(p,w);
  for(const b of boxes.slice(0,i))
   assert.ok(boxes[i].some((axis,j)=>span(axis,b[j])<=eps),'пересечение деталей '+i);
 }
}

test('175 · подмена входа гаражными воротами запрещена',()=>{
 assert.deepEqual(ids,[176,...mounted]);
 const h=house(drive);
 assert.deepEqual(build(h,h.walls[0],175),[]);
 const gate={kind:'garage_door',width:3,u:2.4,b:0,t:2.4,panes:1};
 assert.throws(()=>house({...drive,keep:[{wall:0,openings:[entry,gate]}]}),/роль двери/);
});

for(const id of [176,...mounted])test(id+' · объём, повтор, масштаб и цвет',()=>{
 const h=house(id===176?drive:bare),w=h.walls[id===176?0:1],before=structuredClone(h);
 const base=build(h,w,id);
 inspect(base,w);
 for(const scale of [.75,1,1.25]){
  const opts={scale,color:'#fedC02',material:null};
  const parts=build(h,w,id,opts);
  inspect(parts,w);
  assert.ok(parts.some(p=>p.color===opts.color));
  assert.deepEqual(parts,build(h,w,id,opts));
  if(scale!==1)assert.notDeepEqual(parts.map(bounds),base.map(bounds));
 }
 assert.deepEqual(h,before);
});

test('176 · проезд отделён от дорожки, лестницы и входа',()=>{
 const h=house(drive),parts=build(h,h.walls[0],176);
 const feet=parts.filter(p=>Math.abs(bounds(p)[1][0]+h.c.base)<eps);
 assert.equal(feet.length,4);
 for(const p of parts){
  const [[left,right],,[,end]]=bounds(p);
  assert.ok(left>.3&&right<5&&end<drive.site.depth);
 }
 for(const change of [{gateWidth:2},{depth:4},{obstacles:[[.4,3,4.9,4,1]]}]){
  const blocked=house({...drive,site:{...drive.site,...change}});
  assert.deepEqual(build(blocked,blocked.walls[0],176),[]);
 }
 assert.deepEqual(build(h,h.walls[1],176),[]);
});

test('Стыки, наличники, рельеф, fixed и keep на всех гранях',()=>{
 const wing={wall:1,from:1,to:7,depth:4,floors:1,roof:'flat',rise:0};
 const seen=new Set();
 for(const c of [{},{plan:'bar',wings:[wing]},{plan:'court',depth:10},{casing:'crown'}]){
  const h=house(c),locked=house({...c,fixed:h.walls.map(w=>w.openings)});
  for(const w of locked.walls)for(const id of mounted){
   const parts=build(locked,w,id);
   if(parts.length)seen.add(id);
   assert.deepEqual(parts,build(h,h.walls[w.index],id));
   for(const p of parts)checkWall(locked,w,id,p);
  }
 }
 assert.deepEqual(seen,new Set(mounted));
});

function checkWall(h,w,id,p){
 const [x,y]=bounds(p);
 for(const {outer:o} of h.metrics.details[w.index].items)
  assert.ok(span(x,[o.u-o.width/2,o.u+o.width/2])<=0||span(y,[o.b,o.t])<=0);
 if(w.join)assert.ok(span(x,[w.join.from,w.join.to])<=0);
 for(const [u,v] of p.points){
  assert.ok(v>w.ground[0]+u/w.length*(w.ground[1]-w.ground[0]));
  assert.ok(id===180?v<0:v>0);
 }
}

test('Нет места, мало цоколя, неизвестная позиция',()=>{
 const h=house(bare),w=h.walls[1];
 for(const id of mounted)assert.deepEqual(build(h,{...w,margins:[3,3]},id),[]);
 const low=house({...bare,grade:0,base:.18});
 assert.deepEqual(build(low,low.walls[1],180),[]);
 assert.deepEqual(build(h,w,184),[]);
 assert.deepEqual(build(null,null,177),[]);
 assert.deepEqual(build(h,{index:0,openings:[]},177),[]);
});

test('Граница участка и сплошное окно с наличником',()=>{
 const plot={bounds:[0,-4,12,8],front:null,streets:{front:[0]}};
 const flush=house({...bare,plan:'bar',plot,grade:0});
 for(const id of mounted)assert.deepEqual(build(flush,flush.walls[1],id),[]);
 const window={kind:'window',u:4,width:7,b:.12,t:2.66,panes:4};
 const h=house({plan:'bar',grade:0,keep:[{wall:1,openings:[window]}],floors:1,deck:'none',casing:'board'});
 for(const id of mounted.filter(id=>id!==180))assert.deepEqual(build(h,h.walls[1],id),[]);
 assert.ok(build(h,h.walls[1],180).length);
});

test('Выносные площадки, угол и лестница остаются свободными',()=>{
 const side={wall:1,floor:2,u:4,span:4,projection:2,cover:false};
 const h=house({plan:'bar',deck:'none',decks:[side]});
 for(const id of mounted)for(const w of h.walls.slice(0,2)){
  const strip=w.index===0?[5,7]:[2,6];
  for(const p of build(h,w,id))assert.ok(span(bounds(p)[0],strip)<=0);
 }
 const noDrive=house({...drive,site:null});
 assert.deepEqual(build(noDrive,noDrive.walls[0],176),[]);
});

test('Цвет trim и неподдерживаемые параметры',()=>{
 const h=house(bare),w=h.walls[1];
 h.colors={trim:'#abbccd'};
 for(const id of mounted){
  assert.ok(build(h,w,id,{color:null}).some(p=>p.color===h.colors.trim));
  for(const scale of [.74,1.26,Infinity,NaN])assert.deepEqual(build(h,w,id,{scale}),[]);
 }
});

test('JSON из документации воспроизводит все восемь примеров и отказ 175',()=>{
 const md=readFileSync(new URL('../docs/hybrid/gf21/equipment21.md',import.meta.url),'utf8');
 const cases=JSON.parse(md.split('```json')[1].split('```')[0]);
 assert.deepEqual(cases.map(c=>c.id),[175,...ids]);
 for(const {id,wall,overrides,count} of cases){
  const h=house(overrides),w=h.walls[wall],parts=build(h,w,id);
  assert.equal(parts.length,count,String(id));
  if(id!==175)inspect(parts,w);
 }
});

import test from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {ids,build} from '../tools/hybrid/fresh/synth/light21.mjs';

const house=options=>geometryOnly(lib,{...lib.defaults,...options});
const entry={kind:'entry',u:6,b:0,t:2.42,width:1.22,panes:1};
const window={kind:'window',u:4.5,b:.65,t:2.55,width:1,panes:1};
const site={gate:6,depth:8,width:1.2,gateWidth:2};
const examples={137:{deck:'terrace',canopy:true},138:{roof:'flat'},141:{site}};
const run=(h,id,opts)=>build(h,h.walls[0],id,opts);
const range=(p,i)=>[Math.min(...p.points.map(q=>q[i])),Math.max(...p.points.map(q=>q[i]))];
const bounds=p=>[range(p,0),range(p,1),[p.z,p.z+p.depth]];
const intersects=(a,b)=>a.every(([lo,hi],i)=>Math.min(hi,b[i][1])-Math.max(lo,b[i][0])>1e-8);

function check(p,w){
 const {points,z,depth,color,opening}=p;
 assert.ok(points.length>=3&&new Set(points.map(String)).size===points.length);
 assert.ok(points.flat().every(Number.isFinite)&&z>=0&&depth>0&&Number.isFinite(z+depth));
 assert.match(color,/^#[0-9a-f]{6}$/i);
 assert.ok(opening===undefined||w.openings[opening]?.kind==='entry');
 const [[l,r],[b,t]]=bounds(p);
 assert.ok(l>=0&&r<=w.length&&l<r&&b<t);
 const area=points.reduce((s,[x,y],i)=>s+x*points[(i+1)%points.length][1]-y*points[(i+1)%points.length][0],0);
 assert.ok(area>0);
 for(const o of w.openings)assert.ok(r<=o.u-o.width/2||l>=o.u+o.width/2||t<=o.b||b>=o.t);
}

test('gf834 · только приборы 133–143, без подмены сценариев призмами',()=>{
 assert.deepEqual(ids,Array.from({length:11},(_,i)=>133+i));
 const h=house();
 for(const id of [132,144,145,146,147,148])assert.deepEqual(run(h,id),[]);
 assert.deepEqual(build(null,null,133),[]);
});
for(let id=133;id<=143;id++)test('gf834 · геометрия, повтор, масштаб и цвет '+id,()=>{
 const input=examples[id]??{},h=house(input),before=structuredClone(h);
 const original=run(h,id);
 assert.ok(original.some(p=>p.lens===true));
 assert.ok(original.some(p=>!('lens' in p)));
 assert.ok(original.length>=2);
 assert.deepEqual(run(house(input),id),original);
 for(const scale of [.75,1,1.25]){
  const shapes=run(h,id,{scale,color:'#abcdef',material:null});
  assert.ok(shapes.some(p=>p.color==='#abcdef'));
  assert.ok(shapes.every(p=>p.lens===true?p.color==='#ffe2a6':!('lens' in p)&&p.color==='#abcdef'));
  if(scale!==1)assert.notDeepEqual(shapes.map(bounds),original.map(bounds));
  shapes.forEach((p,i)=>{
   check(p,h.walls[0]);
   assert.ok(!shapes.slice(i+1).some(q=>intersects(bounds(p),bounds(q))));
  });
 }
 assert.deepEqual(h,before);
});

test('gf834 · fixed у угла и keep у окна, пара неделима',()=>{
 const fixed=[[{...entry,u:1.41}],[],[],[]];
 const corner=house({plan:'bar',width:9.4,entryAt:.15,deck:'none',fixed});
 const kept=house({deck:'none',keep:[{wall:0,openings:[window,entry]}]});
 for(const h of [corner,kept]){
  const before=structuredClone(h),door=h.walls[0].openings.findIndex(o=>o.kind==='entry');
  assert.deepEqual(run(h,136),[]);
  for(const id of [133,134,135]){
   const shapes=run(h,id);
   assert.ok(shapes.length&&shapes.every(p=>p.opening===door&&range(p,0)[0]>h.walls[0].openings[door].u));
  }
  assert.deepEqual(h,before);
 }
});

test('gf834 · вход, две стороны закрыты или мала высота',()=>{
 for(const openings of [[window,entry,{...window,u:7.5}],[{...entry,t:2}]]){
  const h=house({plan:'bar',deck:'none',keep:[{wall:0,openings}]});
  for(const id of [133,134,135,136])assert.deepEqual(run(h,id),[]);
 }
 const h=house();
 assert.deepEqual(run(h,133,{color:'red'}),[]);
 assert.deepEqual(run(h,133,{scale:1.26}),[]);
 h.colors={trim:'#234567'};
 for(const id of [133,134,135,136]){
  assert.ok(run(h,id).filter(p=>!p.lens).every(p=>p.color===h.colors.trim));
  assert.deepEqual(build(h,h.walls[1],id),[]);
 }
});

test('gf834 · два симметричных фонаря, два торца цилиндра и отдельные корпуса',()=>{
 const h=house(),pair=run(h,136).filter(p=>p.lens);
 assert.equal(pair.length,2);
 assert.deepEqual(range(pair[0],1),range(pair[1],1));
 assert.ok(Math.abs(range(pair[0],0)[0]+range(pair[1],0)[1]-2*entry.u)<1e-8);
 const slices=run(h,135).filter(p=>p.lens);
 const top=slices.filter(p=>range(p,1)[0]>1.85);
 assert.ok(new Set(top.map(p=>range(p,0)[0])).size>=5);
 assert.equal(top.length*2,slices.length);
 assert.ok(run(h,134).find(p=>p.lens).z>0);
 assert.ok(run(h,133).some(p=>new Set(p.points.map(q=>q[0])).size===4));
});

test('gf834 · подвес касается навеса, споты касаются карниза',()=>{
 const h=house(examples[137]),cover=h.platforms.find(p=>p.part==='cover');
 const lights=run(h,137,{scale:1.25});
 assert.equal(Math.max(...lights.map(p=>range(p,1)[1])),cover.center[1]-cover.size[1]/2);
 assert.ok(lights.every(p=>range(p,1)[0]>=entry.t+.05));
 for(const c of [{},{deck:'none',canopy:true,coverRatio:.1},{deck:'none',canopy:true,level:3}]){
  assert.deepEqual(run(house(c),137),[]);
 }
 assert.deepEqual(run(h,138),[]);
 const flat=house(examples[138]);
 for(const p of run(flat,138).filter(p=>!p.lens)){
  assert.equal(range(p,1)[1],flat.eaves-.07);
  assert.ok(p.z+p.depth<=.1);
 }
});

test('gf834 · ступени, настил, отказы при отсутствии опоры или прохода',()=>{
 const h=house(),stairs=h.platforms.filter(p=>p.deck===0&&p.role==='plinth'&&p.size[0]===2);
 const lights=run(h,139).filter(p=>!p.lens);
 for(const b of stairs){
  const face=b.center[2]+b.size[2]/2;
  const onFace=lights.filter(p=>Math.abs(p.z-face)<1e-8);
  assert.equal(onFace.length,2);
  assert.ok(onFace.every(p=>range(p,1)[1]<b.center[1]+b.size[1]/2));
 }
 assert.deepEqual(run(house({deck:'none'}),140),[]);
 assert.deepEqual(run(house({deck:'terrace',span:2.4}),140),[]);
 const extra=house({plan:'bar',decks:[{wall:2,floor:1,u:6,span:4,projection:2}]});
 const posts=build(extra,extra.walls[2],140);
 assert.equal(posts.filter(p=>p.lens).length,2);
 assert.ok(posts.every(p=>p.z>=0&&p.z+p.depth<=2&&range(p,1)[0]>=0));
 assert.deepEqual(build(h,h.walls[1],139),[]);
});

test('gf834 · фонари следуют за диагональной дорожкой и обходят препятствие',()=>{
 assert.deepEqual(run(house(),141),[]);
 const h=house({site:{...site,gate:2}});
 const posts=run(h,141).filter(p=>p.lens);
 assert.equal(posts.length,4);
 for(const i of [0,1])assert.ok(range(posts[i],0)[0]>range(posts[i+2],0)[0]+1);
 const obstacle=[4.9,3.55,5.25,4.1,1];
 const straight=house({site:{...site,obstacles:[obstacle]}});
 const remaining=run(straight,141).filter(p=>p.lens);
 assert.equal(remaining.length,3);
 assert.ok(remaining.every(p=>!intersects(bounds(p),[[4.9,5.25],[-.45,.55],[3.55,4.1]])));
});

test('gf834 · линия по стене прерывается у крыла и у плиты',()=>{
 const h=house({plan:'bar',roof:'flat',wings:[{wall:2,from:4,to:8,floors:1,depth:3,rise:0,roof:'flat'}]});
 for(const id of [142,143]){
  const strips=build(h,h.walls[2],id);
  assert.equal(strips.filter(p=>p.lens).length,2);
  assert.ok(strips.every(p=>range(p,0)[1]<4||range(p,0)[0]>8));
  assert.ok(run(h,id).every(p=>range(p,0)[1]<3.5||range(p,0)[0]>8.5));
 }
 const full=house({plan:'bar',width:7,span:6.2});
 for(const id of [142,143])assert.deepEqual(run(full,id),[]);
});

test('gf834 · локальные координаты и отступы на всех гранях пяти планов',()=>{
 for(const plan of ['bar','cut','wing','bay','court']){
  const h=house({plan,roof:'flat'});
  for(const w of h.walls)for(const id of [138,142,143]){
   const parts=build(h,w,id);
   assert.ok(parts.length>0);
   for(const p of parts){
    check(p,w);
    const [l,r]=range(p,0);
    assert.ok(l>=w.margins[0]&&r<=w.length-w.margins[1]);
   }
  }
 }
});

test('gf834 · несовместимые и неполные входы',()=>{
 const w={index:0,openings:[]};
 for(const id of ids)assert.deepEqual(build({walls:[w]},w,id),[]);
 const h=house();
 assert.deepEqual(run(h,133,{color:null,material:null,scale:1}),run(h,133));
});

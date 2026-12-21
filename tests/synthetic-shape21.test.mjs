import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {ids,build,glass} from '../tools/hybrid/fresh/synth/shape21.mjs';

const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const house=(options={})=>geometryOnly(lib,{...lib.defaults,...options});
const wide={plan:'bar',deck:'none',profile:'wide'};
const examples=new Map([
 [22,{profile:'narrow'}],[23,{}],[24,{}],[25,{}],[26,{}],[27,wide],[28,{}],
 [29,wide],[31,{}],[32,wide],[33,{}],[34,{}],[36,wide],
]);
const panes=parts=>parts.filter(p=>p.glass===true);
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-8,`${x} != ${y}`);
const turn=([x,y],[u,v],[a,b])=>(u-x)*(b-y)-(v-y)*(a-x);
const inside=(poly,p)=>poly.every((a,i)=>turn(a,poly[(i+1)%poly.length],p)>=-1e-8);
const area=poly=>poly.slice(2).reduce((s,p,i)=>s+turn(poly[0],poly[i+1],p)/2,0);

test('shape21 · supported IDs and net area independent of winding',()=>{
 assert.deepEqual(ids,[...examples.keys()]);
 const triangle={points:[[1,1],[1,4],[5,1]]};
 near(glass([triangle,{...triangle,glass:true}]),6);
 near(glass([]),0);
});

for(const [id,config] of examples)test('shape21 · '+id+' on geometryOnly wall 0',()=>{
 const h=house(config),w=h.walls[0],copy=structuredClone(h);
 for(const scale of [.75,1,1.25]){
  const opts={scale,color:'#dca105',material:null};
  const parts=build(h,w,id,opts);
  assert.ok(glass(parts)>0);
  assert.deepEqual(parts,build(h,w,id,opts));
  assert.deepEqual(h,copy);
  near(glass(parts),panes(parts).reduce((s,p)=>s+area(p.points),0));
  for(const p of parts){
   assert.match(p.color,/^#[a-f0-9]{6}$/i);
   assert.ok(p.z>=0&&p.depth>0&&Number.isFinite(p.z+p.depth));
   assert.ok(p.points.length>=3&&area(p.points)>0);
   assert.equal(new Set(p.points.map(q=>q.join(','))).size,p.points.length);
   for(const [x,y] of p.points){
    assert.ok(inside(p.points,[x,y]));
    assert.ok(x>=0&&x<=w.length&&y>=0);
    const j=w.top.findIndex(([u],i)=>i&&u>=x);
    const [a,b]=w.top[j-1],[u,v]=w.top[j];
    assert.ok(y<=b+(v-b)*(x-a)/(u-a)-.1);
    if(id===29||id===36){
     assert.ok(y>h.eaves);
     assert.equal(p.opening,undefined);
    }else{
     const o=w.openings[p.opening];
     assert.equal(o.kind,'window');
     assert.ok(Math.abs(x-o.u)<=o.width/2+1e-8&&y>=o.b-1e-8&&y<=o.t+1e-8);
    }
   }
  }
  for(const opening of new Set(parts.map(p=>p.opening))){
   const group=parts.filter(p=>p.opening===opening);
   if(opening!==undefined){
    const mask=group.shift(),o=w.openings[opening];
    near(area(mask.points),o.width*(o.t-o.b));
    assert.ok(mask.z>.07);
    for(const p of group)assert.ok(p.z>=mask.z+mask.depth-1e-8);
   }
   assert.equal(group[0].color,opts.color);
   assert.ok(panes(group).length);
   if([31,32].includes(id))assert.equal(panes(group).length,id-29);
   if([26,27,28,36].includes(id))assert.equal(group[0].points.length,({26:4,27:5,28:3,36:3})[id]);
   if(id!==33&&id!==34&&id!==31&&id!==32)for(const p of panes(group)){
    assert.ok(p.points.every(q=>inside(group[0].points,q)));
    assert.ok(p.z>=group[0].z+group[0].depth-1e-8);
   }
  }
 }
});

test('shape21 · fixed and keep lock the full wall, including the gable',()=>{
 const h=house(wide),fixed=h.walls.map(w=>w.openings);
 for(const mode of [{fixed},{keep:[{wall:0,openings:fixed[0]}]}]){
  const locked=house({...wide,...mode});
  for(const id of ids)assert.deepEqual(build(locked,locked.walls[0],id),[]);
 }
});

test('shape21 · reject obstructions, insufficient space, wrong roof and unsupported IDs',()=>{
 const h=house(),w=h.walls[0];
 for(const id of ids){
  assert.deepEqual(build(h,{...w,top:[[0,.2],[w.length,.2]]},id),[]);
  assert.deepEqual(build(h,{...w,join:{top:[[0,10],[w.length,10]]}},id),[]);
 }
 for(const id of [30,35,100])assert.deepEqual(build(h,w,id),[]);
 for(const id of [26,27,29,36])assert.deepEqual(build(h,h.walls[1],id),[]);
 const small={...w,openings:[{...w.openings[0],width:.4}]};
 assert.deepEqual(build(h,small,32),[]);
 const duplicate={...w,openings:[w.openings[0],w.openings[0]]};
 assert.deepEqual(build(h,duplicate,22),[]);
});

test('shape21 · independent paired and triple frames separated by wall joints',()=>{
 const h=house(wide),w=h.walls[0];
 for(const id of [31,32]){
  const parts=build(h,w,id);
  const group=parts.filter(p=>p.opening===parts[0].opening);
  const frames=group.slice(1).filter(p=>!p.glass);
  assert.equal(frames.length,id-29);
  for(const [i,p] of frames.entries()){
   assert.ok(panes(group)[i].points.every(q=>inside(p.points,q)));
   if(i)assert.ok(frames[i-1].points[1][0]<p.points[0][0]);
  }
 }
});

test('shape21 · narrow arch, half-circle, circle, ellipse, palette and old grid depth',()=>{
 const h=house({profile:'narrow'}),w=h.walls[0],o=w.openings[0];
 h.colors={main:'#aabbcc',trim:'#888888',glass:'#001122'};
 h.metrics.details[0].items[0].parts.push({layer:'transom',depth:.093});
 for(const id of [22,23,24,25]){
  const [mask,frame,cell]=build(h,w,id);
  assert.ok(mask.z>.093);
  assert.deepEqual([mask.color,frame.color,cell.color],Object.values(h.colors));
  const a=o.width/2,d=(o.t-o.b)/2,y=o.b+d;
  if(id===22){
   near(frame.points[0][1],o.b);
   near(frame.points[2][1],o.t-a);
  }
  for(const [x,v] of frame.points.slice(id===22?2:0)){
   const center=id===22?o.t-a:id===23?y-a/2:y;
   near(((x-o.u)/a)**2+((v-center)/(id===25?d:a))**2,1);
   if(id===23)assert.ok(v>=center-1e-8);
  }
  if(id===24)near(glass([cell]),24*Math.sin(Math.PI/24)*(a-.07/Math.cos(Math.PI/48))**2);
 }
});

test('shape21 · actual roof slopes on both sides, no shelf, no cut through ridge',()=>{
 const h=house(wide),w=h.walls[0],ridge=w.top[1][0];
 for(const id of [26,27]){
  const parts=build(h,w,id);
  const frames=parts.filter(p=>!p.glass&&p.points.length===id-22&&p.color===parts[1].color);
  assert.equal(frames.length,id===26?2:1);
  for(const {points,opening} of frames){
   const o=w.openings[opening];
   near(Math.max(...points.map(p=>p[1])),o.t);
   if(id===27)near(points[3][0],ridge);
   for(let j=2;j<points.length-1;j++){
    const [x,y]=points[j],[a,b]=points[j+1];
    near((b-y)/(a-x),x>ridge?-1/3:1/3);
   }
  }
 }
 const low={...w,top:[[0,6.4],[ridge,5.75],[12,6.4]]};
 assert.deepEqual(build(h,low,27),[]);
});

test('shape21 · separate solid surrounds, stepped depth, no double-counted volume',()=>{
 const h=house(wide),w=h.walls[0];
 for(const id of [33,34])for(const scale of [.75,1.25]){
  const group=build(h,w,id,{scale}).filter(p=>p.opening===0);
  const front=p=>p.z+p.depth;
  const max=Math.max(...group.map(front));
  for(const p of panes(group))near(max-front(p),scale*(id===33?.045:.14));
  assert.ok(group.some(p=>!p.glass&&p.z>=front(group[0])&&front(p)<max&&p.depth>.024));
  for(const [i,p] of group.entries())for(const q of group.slice(i+1)){
   const gap=(a,b)=>Math.max(Math.min(...a)-Math.max(...b),Math.min(...b)-Math.max(...a));
   assert.ok(gap([p.z,front(p)],[q.z,front(q)])>=-1e-8||
    [0,1].some(k=>gap(p.points.map(v=>v[k]),q.points.map(v=>v[k]))>=-1e-8));
  }
 }
});

test('shape21 · shed, folded roof, very low gable and missing colors',()=>{
 const shed=house({...wide,roof:'shed'});
 assert.ok(glass(build(shed,shed.walls[3],26))>0);
 assert.deepEqual(build(shed,shed.walls[3],27),[]);
 const folded=house({...wide,fold:.5});
 assert.ok(glass(build(folded,folded.walls[0],27))>0);
 const low=house({...wide,rise:.4});
 for(const id of [29,36])assert.deepEqual(build(low,low.walls[0],id),[]);
 for(const p of build(low,low.walls[0],22))assert.match(p.color,/^#[a-f0-9]{6}$/i);
});

test('shape21 · plan and profile matrix with old transoms, thick casing and asymmetric ridge',t=>{
 const counts=Object.fromEntries(ids.map(i=>[i,0]));
 let walls=0;
 for(const plan of Object.keys(lib.plans))for(const profile of Object.keys(lib.profiles)){
  const h=house({plan,profile,deck:'none',casing:'crown',grid:'thirds',ridgeAt:.42});
  for(const w of h.walls){
   walls++;
   for(const id of ids){
    const parts=build(h,w,id,{scale:1.25});
    if(!parts.length)continue;
    counts[id]++;
    assert.ok(glass(parts)>0);
    for(const p of parts){
     assert.ok(area(p.points)>1e-8);
     for(const [i,a] of p.points.entries()){
      const b=p.points[(i+1)%p.points.length],c=p.points[(i+2)%p.points.length];
      assert.ok(turn(a,b,c)>1e-12);
     }
    }
    const lights=panes(parts);
    for(const [i,p] of lights.entries())for(const q of lights.slice(i+1)){
     const separated=[0,1].some(k=>{
      const a=p.points.map(v=>v[k]),b=q.points.map(v=>v[k]);
      return Math.max(...a)<Math.min(...b)||Math.max(...b)<Math.min(...a);
     });
     assert.ok(separated);
    }
   }
  }
 }
 t.diagnostic(JSON.stringify({walls,counts}));
 assert.ok(Object.values(counts).every(n=>n>0));
});

test('shape21 · asymmetric gable and missing geometry reject safely',()=>{
 const h=house({...wide,width:7,ridgeAt:.8,rise:1}),w=h.walls[0];
 for(const id of [29,36]){
  assert.deepEqual(build({c:h.c,eaves:h.eaves},w,id),[]);
  assert.deepEqual(build({...h,r:{...h.r,clearance:.01}},w,id),[]);
 }
 const parts=build(h,w,29,{scale:1.25});
 assert.ok(parts.length);
 for(const [x,y] of parts[0].points){
  assert.ok(y>=h.eaves+.18-1e-8);
  for(const [i,[u,v]] of w.top.slice(1).entries()){
   const [a,b]=w.top[i];
   assert.ok(((x-a)*(v-b)-(y-b)*(u-a))/Math.hypot(u-a,v-b)>=.18-1e-8);
  }
 }
});

test('shape21 · reject screen and excessive outward projection',()=>{
 const h=house(),w=h.walls[0];
 const screen={base:0,height:10,axis:[1,0],normal:[0,-1],pts:[[0,-.1],[12,-.1],[12,-.3],[0,-.3]]};
 for(const id of ids)assert.deepEqual(build({...h,screens:[screen]},w,id),[]);
 const tight={...h,r:{...h.r,clearance:.13}};
 assert.ok(glass(build(tight,w,22))>0);
 assert.deepEqual(build(tight,w,34),[]);
});

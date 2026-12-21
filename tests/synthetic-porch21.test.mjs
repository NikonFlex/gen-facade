import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {readFileSync} from 'node:fs';
import {build,ids} from '../tools/hybrid/fresh/synth/porch21.mjs';

const all=Array.from({length:15},(_,i)=>74+i);
const house=(options={})=>geometryOnly(lib,{deck:'none',floors:1,...options});
const draw=(h,id,opts)=>build(h,h.walls[0],id,opts);
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-8,x+' ≠ '+y);
const range=(p,k)=>[Math.min(...p.points.map(v=>v[k])),Math.max(...p.points.map(v=>v[k]))];
const top=p=>range(p,1)[1];
const bottom=p=>range(p,1)[0];
const site={gate:6,depth:8,width:1,gateWidth:1.6};

function checkShape(p,w){
 assert.equal(w.openings[p.opening].kind,'entry');
 assert.match(p.color,/^#[0-9a-f]{6}$/i);
 assert.ok(p.z>=0&&p.depth>0&&Number.isFinite(p.z+p.depth));
 const a=p.points,n=a.length;
 assert.equal(new Set(a.map(String)).size,n);
 assert.ok(n>=3&&a.every(([x,y])=>Number.isFinite(x+y)&&x>=0&&x<=w.length));
 const cross=([x,y],[u,v],[s,t])=>(u-x)*(t-y)-(v-y)*(s-x);
 const edge=i=>q=>cross(a[i],a[(i+1)%n],q);
 assert.ok(a.reduce((sum,v,i)=>sum+edge(i)([0,0]),0)>1e-9);
 for(let i=0;i<n;i++)for(let j=i+2;j<n;j++){
  if(i===0&&j===n-1)continue;
  const separated=(k,l)=>edge(k)(a[l])*edge(k)(a[(l+1)%n])>0;
  assert.ok(separated(i,j)||separated(j,i)||[0,1].some(k=>{
   const span=t=>[a[t][k],a[(t+1)%n][k]];
   return Math.max(...span(i))<Math.min(...span(j))||Math.max(...span(j))<Math.min(...span(i));
  }));
 }
}

test('gf#831 · вариантам нужны вход и площадка, чужая стена остаётся пустой',()=>{
 assert.deepEqual(ids,all);
 const h=house();
 for(const id of all){
  assert.deepEqual(build(h,h.walls[1],id),[]);
  assert.deepEqual(draw({...h,decks:[]},id),[]);
 }
 assert.deepEqual(draw(h,89),[]);
 assert.deepEqual(build(null,null,74),[]);
});

test('gf#831 · fixed, keep, повтор, цвет, масштаб и простой контур',()=>{
 const fixed=house().walls.map(w=>w.openings);
 for(const lock of [{fixed},{keep:[{wall:0,openings:fixed[0]}]}]){
  const h=house(lock),before=structuredClone(h);
  for(const id of all){
   const samples=[.75,1,1.25].map(scale=>{
    const opts={color:'#aB9401',scale,material:null},parts=draw(h,id,opts);
    assert.ok(parts.length>0,String(id));
    assert.deepEqual(parts,draw(h,id,opts));
    for(const p of parts){
     checkShape(p,h.walls[0]);
     assert.equal(p.color,'#aB9401');
    }
    return parts;
   });
   assert.notDeepEqual(samples[0],samples[2]);
  }
  assert.deepEqual(h,before);
 }
});

function outsideDoor(p,door){
 const [a,b]=range(p,0);
 assert.ok(b<=door.u-door.width/2||a>=door.u+door.width/2);
}
test('74–81 · одна кровля, свободный проход, порог и конфликт с окном',()=>{
 const h=house(),w=h.walls[0],door=w.openings.find(o=>o.kind==='entry');
 const double=house({canopy:true}),balcony=house({floors:2,deck:'both'});
 for(const id of all.filter(i=>i<=81)){
  assert.deepEqual(draw(double,id),[]);
  assert.deepEqual(draw(balcony,id),[]);
  const parts=draw(h,id);
  assert.ok(parts.some(p=>p.z===0&&bottom(p)>door.t));
  for(const p of parts.filter(p=>bottom(p)<=door.t)){
   outsideDoor(p,door);
  }
  const window={kind:'window',u:6,b:2.5,t:5.25,width:.5};
  assert.deepEqual(build(h,{...w,openings:[...w.openings,window]},id),[]);
 }
 const raised={...w,openings:w.openings.map(o=>o===door?{...o,b:.1}:o)};
 for(const id of all)assert.deepEqual(build(h,raised,id),[]);
});

test('74–80 · уклоны, свод, консоли, стойки и вальма с понижением к краю',()=>{
 const h=house(),roof=id=>draw(h,id)[0];
 const slope=p=>Math.abs((p.points[1][1]-p.points[0][1])/(p.points[1][0]-p.points[0][0]));
 assert.ok(slope(roof(74))>0&&slope(roof(74))<slope(roof(79)));
 assert.ok(roof(79).depth>roof(74).depth);
 assert.equal(roof(75).points.length,6);
 assert.ok(roof(76).points.length>12);
 const brackets=draw(h,77).filter(p=>bottom(p)<2.42);
 assert.ok(brackets.length>=4&&brackets.every(p=>bottom(p)>0));
 const posts=draw(h,78).filter(p=>bottom(p)===0);
 assert.equal(posts.length,2);
 for(const p of posts)assert.ok(p.z+p.depth<=1);
 const hip=draw(h,80);
 assert.ok(hip.length>3&&top(hip[0])>top(hip.at(-1)));
 hip.slice(1).forEach((p,i)=>near(hip[i].z+hip[i].depth,p.z));
});

test('81 · продолжение плоскостей на смещённом коньке, отказ поперёк уклона',()=>{
 const h=house({ridgeAt:.54}),[p]=draw(h,81);
 for(const [x,y] of p.points.slice(p.points.length/2))near(y,Math.min(...h.planes.map(([a,,c])=>a*x+c)));
 assert.deepEqual(draw(house({roof:'shed'}),81),[]);
 assert.deepEqual(draw(house({floors:2}),81),[]);
});

test('82–88 · выходы и примыкания на двух цоколях, уклон за входной гранью',()=>{
 for(const base of [.18,1.8]){
  const h=house({base,grade:20,site}),st=h.metrics.approach.stairs;
  const left=draw(h,82),right=draw(h,83);
  assert.equal(left.length,st.risers-1);
  assert.deepEqual(draw(h,84),left.concat(right));
  for(const [i,p] of left.entries()){
   near(bottom(p),-base);
   near(top(p),-(i+1)*st.rise);
   near(range(p,0)[1],5-i*st.tread);
   near(range(right[i],0)[0],7+i*st.tread);
  }
  const rails=draw(h,85);
  assert.ok(rails.length>=2);
  for(const p of rails){
   const [a,b]=range(p,0);
   assert.ok((b<=5||a>=7)&&p.z>=st.depth&&p.z+p.depth<=st.foot+1e-8);
  }
  const caps=draw(h,87);
  assert.equal(caps.length,left.length);
  caps.forEach((p,i)=>{
   near(bottom(p),top(left[i]));
   near(p.z,st.depth+i*st.tread);
   near(p.depth,st.tread);
   assert.ok(top(p)<0);
  });
 }
});

test('88 · боковой клин от земли до настила и место для схода',()=>{
 const [p]=draw(house(),88);
 assert.equal(p.points.length,3);
 near(top(p),0);near(bottom(p),-.45);
 const [a,b]=range(p,0);
 assert.ok(a===7||b===5);
 near(b-a,.45*8);
 assert.deepEqual(draw(house({base:1.8}),88),[]);
});

test('82–88 · препятствие и граница, без частичного двустороннего марша',()=>{
 const h=house({deck:'terrace',span:4,site:{...site,obstacles:[[3.6,1.1,3.9,1.6,2]]}});
 assert.deepEqual(draw(h,82),[]);
 assert.ok(draw(h,83).length);
 assert.deepEqual(draw(h,84),[]);
 const narrow=house({width:8,base:1.8});
 for(const id of [82,83,84,88])assert.deepEqual(draw(narrow,id),[]);
});

test('77, 78 · стойка и консоль не сужают заданную дорожку на площадке',()=>{
 const h=house({site:{...site,width:2,gateWidth:2}});
 for(const id of [77,78])assert.deepEqual(draw(h,id),[]);
 assert.ok(draw(h,74).length);
});

test('87 · при исчерпанной высоте первого подъёма накладка невозможна',()=>{
 assert.deepEqual(draw(house({base:.32}),87),[]);
 const h=house({base:.319});
 const last=draw(h,87).at(-1);
 assert.ok(top(last)+h.c.base<=h.r.step+1e-8);
});

test('74–88 · соседний настил, балкон, замкнутый двор и палитра',()=>{
 const deck={wall:0,floor:1,u:3,span:2.5,projection:2,cover:false};
 const terrace=house({decks:[deck]});
 assert.deepEqual(draw(terrace,82),[]);
 assert.ok(draw(terrace,83).length);
 const over=house({floors:2,decks:[{...deck,floor:2,u:6}]});
 for(const id of all.filter(i=>i<=81))assert.deepEqual(draw(over,id),[]);
 const h=house({plan:'court',grade:-2,colors:{roof:'#123456'}});
 assert.equal(draw(h,74)[0].color,'#123456');
 const colored={...h,colors:{trim:'#882211'}};
 assert.equal(draw(colored,78)[1].color,'#882211');
 for(const id of all)assert.ok(draw(h,id).length);
});

test('80 · три ската, ошибка высоты переднего ската до 6 мм',()=>{
 const h=house();
 for(const scale of [.75,1,1.25]){
  const [ridge,...front]=draw(h,80,{scale});
  const end=front.at(-1).z+front.at(-1).depth;
  const edge=ridge.points[2][1],rise=top(ridge)-edge;
  for(const p of front){
   for(const z of [p.z,p.z+p.depth]){
    const target=edge+rise*(end-z)/(end-ridge.depth);
    assert.ok(Math.abs(target-top(p))<=.006+1e-8);
   }
   for(const [x,y] of p.points.slice(3,5)){
    const half=range(p,0)[1]-6;
    near(y,top(ridge)-rise*Math.abs(x-6)/half);
   }
  }
 }
});

// genfacade/porch_roofs.py::_wing_walls places walls along the landing, up to the soffit.
test('86 · стенки снаружи площадки до низа кровли, отказ у окна',()=>{
 const h=house(),w=h.walls[0],parts=draw(h,86);
 assert.equal(parts.length,2);
 for(const p of parts){
  near(p.z,0);near(p.depth,1);
  near(bottom(p),-h.c.base);
  near(top(p),bottom(draw(h,78)[0]));
 }
 near(range(parts[0],0)[1],5);
 near(range(parts[1],0)[0],7);
 const window={kind:'window',u:4.7,width:.45,b:.8,t:2};
 assert.deepEqual(build(h,{...w,openings:[...w.openings,window]},86),[]);
});

test('gf#831 · все примеры overrides воспроизводятся без пересечений и изменения дома',()=>{
 const doc=readFileSync(new URL('../docs/hybrid/gf21/porch21.md',import.meta.url),'utf8');
 const cases=JSON.parse(doc.split('```json\n')[1].split('\n```')[0]);
 assert.deepEqual(Object.keys(cases).map(Number),all);
 for(const id of all){
  const h=geometryOnly(lib,cases[id]),before=JSON.stringify(h);
  const parts=draw(h,id);
  assert.ok(parts.length,String(id));
  assert.equal(JSON.stringify(h),before);
  assert.deepEqual(draw(geometryOnly(lib,cases[id]),id),parts);
  const boxes=[];
  for(const p of parts){
   checkShape(p,h.walls[0]);
   const box=[range(p,0),range(p,1),[p.z,p.z+p.depth]];
   assert.ok(boxes.every(b=>b.some(([a,c],i)=>c<=box[i][0]+1e-8||box[i][1]<=a+1e-8)),String(id));
   boxes.push(box);
  }
  for(const p of h.platforms){
   assert.ok(!p.angle);
   const other=p.center.map((v,i)=>[v-p.size[i]/2,v+p.size[i]/2]);
   assert.ok(boxes.every(box=>other.some(([a,b],i)=>b<=box[i][0]+1e-8||box[i][1]<=a+1e-8)),String(id));
  }
 }
});

test('81 · профиль независим от исходного конька, в том числе при изломе',()=>{
 for(const config of [{roof:'flat'},{fold:.6,breakRun:.75},{roof:'gable'}]){
  const h=house(config),before=structuredClone(h);
  const [p]=draw(h,81);
  assert.ok(p);
  for(const point of p.points)point[1]+=1;
  assert.deepEqual(h,before);
 }
});

test('77, 78 · при keep можно раздвинуть опоры на широкой террасе',()=>{
 const config={deck:'terrace',span:4};
 const openings=house(config).walls[0].openings.map(o=>o.kind==='entry'?{...o,u:6.4}:o);
 const h=house({...config,keep:[{wall:0,openings}]}),door=openings.find(o=>o.kind==='entry');
 for(const id of [77,78]){
  const [cover,...supports]=draw(h,id);
  assert.ok(cover&&supports.length>=2);
  for(const p of supports){
   const [a,b]=range(p,0);
   outsideDoor(p,door);
   assert.ok(a>=range(cover,0)[0]&&b<=range(cover,0)[1]&&a>=4&&b<=8);
  }
  assert.deepEqual(h.walls[0].openings,openings);
 }
});

test('85 · на обеих сторонах марша отклонение от линии подъёма до 6 мм, непрерывные стыки',()=>{
 for(const base of [.18,.32,.45,.9,1.8])for(const scale of [.75,1,1.25]){
  const h=house({base,site,grade:20}),st=h.metrics.approach.stairs;
  const rails=draw(h,85,{scale}),t=.055*scale;
  for(const sign of [-1,1]){
   const edge=st.x+sign*st.width/2;
   const line=rails.filter(p=>sign*(p.points[0][0]-st.x)>0).sort((a,b)=>a.z-b.z);
   assert.ok(line.length);
   near(line[0].z,st.depth);
   near(top(line[0]),h.r.rail);
   near(top(line.at(-1)),h.r.rail-(st.risers-1)*st.rise);
   near(line.at(-1).z+line.at(-1).depth,st.foot);
   for(const [i,p] of line.entries()){
    checkShape(p,h.walls[0]);
    near(range(p,0)[sign<0?1:0],edge);
    near(range(p,0)[sign<0?0:1],edge+sign*t);
    for(const z of [p.z,p.z+p.depth]){
     const ideal=h.r.rail-(z-st.depth)*st.rise/st.tread;
     assert.ok(Math.abs(top(p)-ideal)<=.006+1e-8);
    }
    if(i){
     const prev=line[i-1];
     near(prev.z+prev.depth,p.z);
     assert.ok(top(prev)>=top(p)&&top(p)>bottom(prev));
    }
   }
   checkPosts(line,st,t,base);
  }
 }
});

function checkPosts(line,st,t,base){
 const starts=Array.from({length:st.risers-1},(_,i)=>st.depth+i*st.tread);
 starts.push(st.foot-t);
 for(const z of starts){
  const post=line.filter(p=>p.z>=z-1e-8&&p.z<z+t-1e-8);
  near(post[0].z,z);
  near(post.at(-1).z+post.at(-1).depth,z+t);
  for(const p of post)near(bottom(p),-base);
 }
 for(const p of line){
  if(!starts.some(z=>p.z>=z-1e-8&&p.z<z+t-1e-8))near(top(p)-bottom(p),t);
 }
}

test('85 · пересекающиеся стойки и препятствие с одной стороны исключают обе ветви',()=>{
 const scale=1.25;
 for(const tread of [.12,.1375,.14]){
  const custom={...lib,rules:{...lib.rules,tread}};
  const h=geometryOnly(custom,{deck:'none',base:.18});
  const parts=draw(h,85,{scale});
  if(tread<.1375)assert.deepEqual(parts,[]);
  else assert.ok(parts.length);
 }
 for(const intrusion of [0,5e-9,2e-8]){
  const obstacles=[[7.055-intrusion,1.01,7.2,1.04,2]];
  const h=house({site:{...site,obstacles}});
  assert.equal(draw(h,85).length>0,intrusion<=1e-8);
 }
});

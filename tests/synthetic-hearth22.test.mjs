import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
const house={plan:'bar',width:12,depth:8,grade:0,deck:'none',profile:'narrow'};
const old=geometryOnly(lib,{...house,decor:{items:[114,115]}});
const wall=2,u=6;
const make=(hearth,options={})=>geometryOnly(lib,{...house,decor:{items:[114],hearth,...options}});
test('Очаг задаёт ровно одну трубу, с оголовком на общей оси',()=>{
 const h=make({wall,u});
 assert.deepEqual(h.walls,old.walls);
 for(const id of [114,115]){
  const own=h.decor.parts.filter(p=>p.id===id);
  assert.ok(own.length);
  assert.deepEqual([...new Set(own.map(p=>p.wall))],[wall]);
  const xs=own.flatMap(p=>p.points.map(q=>q[0]));
  assert.ok(Math.abs((Math.min(...xs)+Math.max(...xs))/2-u)<1e-8);
 }
 assert.equal(h.decor.log.filter(r=>r.id===114&&r.status==='applied').length,1);
});
test('Ось очага не переносится при конфликте и запрет оголовка сохраняется',()=>{
 for(const bad of [{wall,u:-1},{wall,u:old.walls[wall].openings[0].u},{wall:77,u},null])
  assert.throws(()=>make(bad),/очаг|деталь|стен|параметр/i);
 assert.throws(()=>make({wall,u},{forbid:[115]}),/запрещена/);
 assert.throws(()=>make({wall,u},{overrides:{115:{wall:wall===0?2:0}}}),/очаг/i);
});
const wing={wall:1,from:.5,to:7.5,depth:4.2,roof:'gable',rise:1.6,floors:1};
const garage={...house,wings:[wing],keep:[{wall:4,openings:[]}],decor:{required:[175],overrides:{175:{wall:4}}}};
test('Гараж занимает заданное нижнее крыло и вырезает проём только в его торце',()=>{
 const h=geometryOnly(lib,garage);
 assert.deepEqual(h.decor.parts.filter(p=>p.cut).map(p=>p.wall),[4]);
 assert.equal(h.decor.parts.find(p=>p.cut).kind,'garage_door');
 assert.throws(()=>geometryOnly(lib,{...garage,wings:[{...wing,to:5}]}),/175/);
 const o={kind:'window',u:2,width:1.2,b:.9,t:2.2,panes:2};
 assert.throws(()=>geometryOnly(lib,{...garage,keep:[{wall:4,openings:[o]}]}),/175/);
});
test('Фиксация ствола и оголовка сохраняет одну и ту же стену',async()=>{
 const {pin21}=await import('../tools/hybrid/fresh/synth/core.mjs');
 let h=make({wall,u});
 for(const id of [114,115]){
  const locks=pin21(h,id);
  const next=make({wall,u},{locks});
  assert.deepEqual(next.decor.parts,h.decor.parts);
  h=next;
 }
 assert.throws(()=>make({wall,u:u+.1},{locks:h.c.decor.locks}));
});

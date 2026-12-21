import {activity} from '../tools/hybrid/fresh/synth/activity.mjs';
import {geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import lib from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};

const win=u=>({kind:'window',u,width:1.2,b:.7,t:2.55,panes:1});
const entry={kind:'entry',u:6,width:1.22,b:0,t:2.42,panes:1};
const fixed=[[entry,win(2),win(10)],[win(4)],[win(3)],[win(4)]];
const rooms=[
 {id:'Кухня-гостиная',floor:1,wall:0,from:0,to:4,use:'kitchen'},
 {id:'Кухня-гостиная',floor:1,wall:2,from:0,to:6,use:'living'},
 {id:'Спальня',floor:1,wall:1,from:0,to:8,use:'bedroom'},
 {id:'Кабинет',floor:1,wall:3,from:0,to:8,use:'bath'},
];
const base={plan:'bar',width:12,depth:8,floors:1,grade:0,deck:'none',base:.45,fixed,rooms};
const sight=(partitions=[])=>({floor:1,tolerance:.1,partitions});
const make=(opts={},sightlines=sight())=>geometryOnly(lib,{...base,sightlines,...opts});
const windowOf=(report,room,wall)=>report.windows.find(w=>w.room===room&&w.wall===wall);
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-9,a+' vs '+b);

test('activity · две независимые разметки, порядок и только именованные комнаты',()=>{
 const h=make();
 const items=[
  {room:'Кухня-гостиная',id:'k1',use:'kitchen',x:4,y:3},
  {room:'Кухня-гостиная',id:'l1',use:'bedroom',x:8,y:7},
  {room:'Спальня',id:'s1',use:'bedroom',x:10,y:4},
  {room:'Спальня',id:'decoy',use:'kitchen',x:1,y:.5},
  {room:'Кабинет',id:'c1',use:'bath',x:2,y:4},
 ];
 const settings={floor:1,items,tolerance:.1};
 const r=activity(h,settings);
 assert.deepEqual(JSON.parse(JSON.stringify(r)),r);
 assert.equal(r.floor,1);
 assert.equal(r.tolerance,.1);
 assert.equal(r.plan,true);
 assert.equal(r.windows.length,4);
 assert.equal(new Set(r.windows.map(w=>w.room+'|'+w.wall+'|'+w.u)).size,r.windows.length);
 const k=windowOf(r,'Кухня-гостиная',0);
 assert.deepEqual([k.x,k.y,k.zone,k.equipment,k.equipmentId,k.state,k.reason],[2,0,'kitchen','kitchen','k1','match',null]);
 near(k.distance,Math.hypot(2,3));
 const l=windowOf(r,'Кухня-гостиная',2);
 assert.deepEqual([l.x,l.y,l.zone,l.equipment,l.equipmentId,l.state,l.reason],[9,8,'living','bedroom','l1','mismatch',null]);
 near(l.distance,Math.hypot(1,1));
 const s=windowOf(r,'Спальня',1);
 assert.deepEqual([s.zone,s.equipment,s.equipmentId,s.state],[ 'bedroom','bedroom','s1','match']);
 const c=windowOf(r,'Кабинет',3);
 assert.deepEqual([c.zone,c.equipment,c.equipmentId,c.state],['bath','bath','c1','match']);
 assert.deepEqual(r.summary,{total:4,match:3,mismatch:1,unknown:0});
 assert.deepEqual(activity(h,{...settings,items:items.slice().reverse()}),r);
 assert.deepEqual(activity(h,{...settings,items:[items[2],items[0],items[4],items[1],items[3]]}),r);
 assert.ok(r.windows.every(w=>w.wall!==0||w.u!==10));
});

test('activity · неоднозначность в допуске и одинаковые назначения',()=>{
 const h=make();
 const diff=[
  {room:'Кухня-гостиная',id:'a',use:'kitchen',x:4,y:2},
  {room:'Кухня-гостиная',id:'b',use:'living',x:2,y:3},
 ];
 const wide=windowOf(activity(h,{floor:1,items:diff,tolerance:.2}),'Кухня-гостиная',0);
 assert.equal(wide.state,'unknown');
 assert.equal(wide.reason,'tie');
 assert.equal(wide.equipment,null);
 assert.equal(wide.equipmentId,null);
 near(wide.distance,Math.hypot(2,2));
 const tight=windowOf(activity(h,{floor:1,items:diff,tolerance:.1}),'Кухня-гостиная',0);
 assert.deepEqual([tight.state,tight.reason,tight.equipment,tight.equipmentId],['match',null,'kitchen','a']);
 const same=[
  {room:'Кухня-гостиная',id:'b',use:'kitchen',x:5,y:4},
  {room:'Кухня-гостиная',id:'a',use:'kitchen',x:2,y:5},
 ];
 const tied=activity(h,{floor:1,items:same,tolerance:.1});
 const k=windowOf(tied,'Кухня-гостиная',0);
 assert.deepEqual([k.state,k.reason,k.equipment,k.equipmentId],[ 'match',null,'kitchen','a']);
 near(k.distance,5);
 assert.deepEqual(activity(h,{floor:1,items:same.slice().reverse(),tolerance:.1}),tied);
});

test('activity · глухая перегородка, проём и только оборудование комнаты',()=>{
 const items=[
  {room:'Кухня-гостиная',id:'behind',use:'living',x:8,y:1},
  {room:'Кухня-гостиная',id:'front',use:'kitchen',x:.5,y:7},
 ];
 const wall=doors=>({a:[6,.2],b:[6,7],doors});
 const solid=windowOf(activity(make({},sight([wall([])])),{floor:1,items,tolerance:.1}),'Кухня-гостиная',0);
 assert.deepEqual([solid.state,solid.equipment,solid.equipmentId],['match','kitchen','front']);
 near(solid.distance,Math.hypot(1.5,7));
 const open=windowOf(activity(make({},sight([wall([{from:.2,to:1.2,bottom:0,top:2.1}])])),{floor:1,items,tolerance:.1}),'Кухня-гостиная',0);
 assert.deepEqual([open.state,open.equipment,open.equipmentId],['mismatch','living','behind']);
 near(open.distance,Math.hypot(6,1));
 const closed=windowOf(activity(make({},sight([wall([{from:2,to:3,bottom:0,top:2.1}])])),{floor:1,items,tolerance:.1}),'Кухня-гостиная',0);
 assert.deepEqual([closed.state,closed.equipmentId],['match','front']);
 const blocked=windowOf(activity(make({},sight([wall([])])),{floor:1,items:[items[0]],tolerance:.1}),'Кухня-гостиная',0);
 assert.deepEqual([blocked.state,blocked.reason,blocked.equipment,blocked.distance],['unknown','blocked',null,null]);
});

test('activity · неизвестный план, отсутствие оборудования или зоны',()=>{
 const items=[
  {room:'Кухня-гостиная',id:'k',use:'kitchen',x:4,y:3},
  {room:'Спальня',id:'s',use:'bedroom',x:10,y:4},
  {room:'Кабинет',id:'c',use:'bath',x:2,y:4},
 ];
 for(const sl of [null,{floor:1,tolerance:.1,partitions:null}]){
  const r=activity(make({},sl),{floor:1,items,tolerance:.1});
  assert.equal(r.plan,false);
  assert.equal(r.windows.length,4);
  assert.ok(r.windows.every(w=>w.state==='unknown'&&w.reason==='plan'&&w.equipment===null&&w.equipmentId===null&&w.distance===null));
 }
 const known=activity(make(),{floor:1,items:items.slice(0,1),tolerance:.1});
 assert.equal(known.plan,true);
 const bedroom=windowOf(known,'Спальня',1);
 assert.deepEqual([bedroom.state,bedroom.reason,bedroom.zone],[ 'unknown','no-equipment','bedroom']);
 const bath=windowOf(known,'Кабинет',3);
 assert.deepEqual([bath.state,bath.reason, bath.zone],['unknown','no-equipment','bath']);
 const empty=activity(make(),{floor:1,items:[],tolerance:.1});
 assert.ok(empty.windows.every(w=>w.state==='unknown'&&w.reason==='no-equipment'));
 assert.equal(empty.summary.unknown,empty.windows.length);
 const h=make();
 const broken={...h,metrics:{...h.metrics,rooms:h.metrics.rooms.map(r=>r.id==='Кабинет'?
  {...r,zones:r.zones.map(z=>({...z,use:null}))}:r)}};
 const z=windowOf(activity(broken,{floor:1,items,tolerance:.1}),'Кабинет',3);
 assert.deepEqual([z.state,z.reason,z.zone,z.equipment],[ 'unknown','no-zone',null,null]);
});

test('activity · неправильные настройки, адреса и координаты',()=>{
 const h=make();
 const item={room:'Кухня-гостиная',id:'a',use:'kitchen',x:4,y:3};
 const good={floor:1,items:[item],tolerance:.1};
 for(const s of [null,[],{},{floor:1,items:[item]},{floor:1,tolerance:.1},
  {...good,extra:1},{...good,floor:0},{...good,floor:2},{...good,floor:1.5},
  {...good,tolerance:-.1},{...good,tolerance:'.1'},{...good,items:'нет'}]){
  assert.throws(()=>activity(h,s),/Активность/);
 }
 for(const bad of [null,{...item,extra:1},{...item,room:undefined},{...item,room:'Нет такой'},
  {...item,room:' Спальня '},{...item,id:''},{...item,id:' a '},{...item,use:''},{...item,use:' kitchen '},
  {...item,x:NaN},{...item,y:Infinity},{...item,x:'4'},{...item,x:13},{...item,y:-1},{...item,x:2,y:0}]){
  assert.throws(()=>activity(h,{...good,items:[bad]}),/Активность/);
 }
 assert.throws(()=>activity(h,{...good,items:[item,{...item,x:5,y:5}]}),/Активность/);
});

test('План оборудования · разрезы и одна общая метка',()=>{
 const h=make(lib.activityExample);
 const r=h.metrics.activity;
 assert.equal(r.rooms.length,1);
 assert.equal(r.rooms[0].windows,2);
 assert.equal(r.summary.match,2);
 const settings=h.c.activity;
 const onWall={...settings.items[0],x:6,y:3};
 assert.throws(()=>make({...lib.activityExample,activity:{...settings,items:[onWall]},
  sightlines:sight([{a:[6,1],b:[6,5],doors:[]}])}),/оборудован/);
 assert.throws(()=>make({...lib.activityExample,activity:{...settings,items:[{...onWall,use:'xxxx'}]}}),/назначение/);
});

test('От высокого проёма и щели нет прямой связи, оценка от края окна выделена отдельно',()=>{
 const item={room:'Кухня-гостиная',id:'плита',use:'kitchen',x:8,y:2};
 const run=(h,items=[item],samples=1)=>activity(h,{floor:1,items,tolerance:.01,samples}).windows.find(w=>w.wall===0);
 for(const d of [{from:0,to:4,bottom:2.2,top:2.8},{from:1.32,to:1.37,bottom:0,top:2}]){
  assert.equal(run(make({},sight([{a:[6,.01],b:[6,6],doors:[d]}]))).reason,'blocked');
 }
 const items=[{...item,x:2,y:.6},{...item,x:2.55,y:.4,id:'стол',use:'living'}];
 assert.equal(run(make(),items).equipment,'kitchen');
 assert.equal(run(make(),items,9).equipment,'living');
 assert.equal(run(make({},null),[]).reason,'plan');
 assert.throws(()=>run(make(),items,2));
});

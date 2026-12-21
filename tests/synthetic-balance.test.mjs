import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {generate,geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {balance} from '../tools/hybrid/fresh/synth/balance.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
const mini=structuredClone(lib);
delete mini.materials;
delete mini.themes;
const brick={svg:'<pattern id="brick" width=".3" height=".1"><rect fill="#aaaaaa"/></pattern>',color:'#aaaaaa'};
const full=structuredClone(lib);
full.materials={brick,slats:brick,wood:{},plaster:{}};
full.themes=[{colors:{main:'#ffffff',roof:'#111111',trim:'#000000',accent:'#000000',plinth:'#999999'},accent_trim:'#ffffff'}];
const base={plan:'bar',width:12,depth:8,grade:0,deck:'none',roof:'flat',floors:1};
const win=(u,width=1,panes=2)=>({kind:'window',u,width,b:.6,t:2.4,panes});
const entry=(u,width=1.22)=>({kind:'entry',u,width,b:0,t:2.42,panes:1});
const makeMini=(options={})=>geometryOnly(mini,{...base,...options});
const makeFull=(options={})=>generate(full,{...base,theme:0,material:'brick',finish:'plain',...options});
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-9,a+' != '+b);
const symmetric=()=>makeFull({fixed:[[win(3),entry(6),win(9)],[],[],[]]});
const finite=x=>Number.isFinite(x);

test('Мини-каталог · геометрия без цветов, зеркальная пара и нулевой контроль',()=>{
 const left=makeMini({fixed:[[entry(6)],[win(2)],[],[]]}),right=makeMini({fixed:[[entry(6)],[win(6)],[],[]]});
 const a=balance(left),b=balance(right);
 assert.equal(a.walls.length,left.walls.length);
 close(a.walls[1].all.offset,-.25);
 close(b.walls[1].all.offset,.25);
 close(a.walls[1].windows.offset,-.25);
 close(b.walls[1].windows.offset,.25);
 close(a.walls[1].all.abs,a.walls[1].windows.abs);
 close(a.walls[1].all.abs,b.walls[1].all.abs);
 assert.equal(a.walls[1].weighted,null);
 assert.equal(b.walls[1].weighted,null);
 const zero=balance(makeMini({fixed:[[entry(6)],[win(2),win(6)],[],[]]}));
 close(zero.walls[1].all.offset,0);
 close(zero.walls[1].windows.offset,0);
 close(zero.walls[1].all.abs,0);
});

test('Все проёмы и только окна считаются отдельно, пустая стена даёт null',()=>{
 const h=makeMini({fixed:[[win(3,1.22),entry(9,2.196/2.42)],[],[],[]],entryAt:.75});
 const r=h.metrics.balance.walls[0];
 close(r.all.offset,0);
 close(r.windows.offset,-.25);
 close(r.windows.abs,.25);
 const e=balance(makeMini({fixed:[[entry(6)],[],[],[]]})).walls[1];
 assert.deepEqual(e,{wall:1,all:{offset:null,abs:null},windows:{offset:null,abs:null},weighted:null});
});

test('Вес по контрасту использует фактическую долю стекла и рамы',()=>{
 const h=makeFull({fixed:[[win(3,1,1),entry(6),win(9,1,2)],[],[],[]]});
 h.colors={...h.colors,main:'#ffffff',trim:'#000000',glass:'#ffffff',door:'#ffffff'};
 const [a,,b]=h.metrics.details[0].items;
 const area=1*1.8,wa=area-a.glass,wb=area-b.glass;
 assert.ok(wa>0&&wb>0);
 const expected=((3*wa+9*wb)/(wa+wb)-6)/12;
 const r=balance(h).walls[0];
 assert.ok(r.weighted);
 const frame=1.22*2.42-(1.22-.14)*(2.42-.14);
 const withDoor=expected*(wa+wb)/(wa+wb+frame);
 close(r.weighted.offset,withDoor);
 close(r.weighted.abs,Math.abs(withDoor));
 assert.ok(r.weighted.windows);
 close(r.weighted.windows.offset,expected);
 assert.ok(expected>0&&expected<1/6);
});

test('Нулевой контраст даёт null, а не ноль смещения',()=>{
 const h=symmetric();
 h.colors={...h.colors,main:'#ffffff',trim:'#ffffff',glass:'#ffffff',door:'#ffffff'};
 const r=balance(h).walls[0];
 close(r.all.offset,0);
 close(r.windows.offset,0);
 assert.equal(r.weighted,null);
});

test('Вес только у двери даёт общий центр, но не центровой вес окон',()=>{
 const h=symmetric();
 h.colors={...h.colors,main:'#ffffff',trim:'#ffffff',glass:'#ffffff',door:'#000000'};
 const r=balance(h).walls[0];
 close(r.weighted.offset,0);
 close(r.weighted.abs,0);
 assert.equal(r.weighted.windows,null);
});

test('Местная стена берётся по контакту отделки из D71, а не по роли цвета',()=>{
 const h=makeFull({fixed:[[win(3),entry(6),{...win(9),b:3.8,t:5.6}],[],[],[]],floors:2,finish:'base'});
 h.colors={...h.colors,main:'#ffffff',accent:'#000000',trim:'#000000',glass:'#000000',door:'#000000'};
 const wall=h.metrics.finishes.walls[0];
 assert.equal(wall.zones.length,1);
 assert.ok(wall.visible.borders[0].parts[0]>0);
 assert.equal(wall.visible.borders[0].main,0);
 assert.ok(wall.visible.borders[2].main>0);
 assert.equal(wall.visible.borders[2].parts[0],0);
 const r=balance(h).walls[0];
 close(r.weighted.offset,.25);
 close(r.weighted.abs,.25);
});

test('Полный каталог generate · отчёт согласован с готовым центром площади',()=>{
 for(const options of [{},{floors:2,finish:'base'},{profile:'wide',seed:5}]){
  const h=makeFull(options),r=balance(h);
  assert.equal(r.walls.length,h.walls.length);
  h.walls.forEach((w,i)=>{
   const c=h.composition.walls[i],wall=r.walls[i];
   assert.equal(wall.wall,i);
   for(const [name,value] of [['all',c.centroid],['windows',c.windowCentroid]]){
    if(value===null){
     assert.deepEqual(wall[name],{offset:null,abs:null});
    }else{
     const expected=(value.x-w.length/2)/w.length;
     close(wall[name].offset,expected);
     close(wall[name].abs,Math.abs(expected));
    }
   }
   if(wall.weighted!==null){
    assert.ok(finite(wall.weighted.offset)&&finite(wall.weighted.abs));
    close(wall.weighted.abs,Math.abs(wall.weighted.offset));
   }
  });
 }
});

test('Подбор темы при фиксированных проёмах · обнуление веса и ничья',()=>{
 const fixture={...base,theme:1,material:'brick',fixed:[[win(3),entry(6),win(9)],[],[],[]]};
 const light={...full.themes[0],colors:{...full.themes[0].colors,accent:'#ffffff'}};
 const catalog={...full,themes:[full.themes[0],light]};
 const choose=options=>generate(catalog,{...fixture,...options});
 const balanceGoal={wall:0,offset:0,minContrast:.01};
 const bands=[{wall:0,from:1,to:5,bottom:0,top:3,role:'accent',material:'brick'}];
 const h=choose({balanceGoal,bands,colors:{glass:'#000000'}});
 assert.equal(h.metrics.finishes.palette.selected,1);
 assert.equal(h.metrics.finishes.palette.candidates[0].loss,null);
 close(h.metrics.balance.walls[0].weighted.windows.offset,0);
 assert.deepEqual(h.walls.map(w=>w.openings),fixture.fixed);
 assert.equal(choose({balanceGoal}).metrics.finishes.palette.selected,1);
 assert.throws(()=>choose({balanceGoal,paletteTarget:{roof:.2}}),/контраст/);
 for(const patch of [{wall:1},{minContrast:1},{offset:.55},{foo:1}]){
  assert.throws(()=>choose({balanceGoal:{...balanceGoal,...patch}}),/центр/);
 }
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {read,lib} from '../tools/hybrid/gf88/scan.mjs';
import {checkGrid} from '../tools/hybrid/fresh/arch37/catalogue.mjs';
import {blank} from '../tools/hybrid/gf10/layout.mjs';
import {menus,variants,panels,sceneFor} from '../tools/hybrid/gf11/menu.mjs';

test('reserve panels exclude all GF10 and original training',()=>{
 const data=panels();
 const past=Object.values(read('outputs/gf10/panel.json')).flat();
 const ids=new Set(past.map(p=>p.id));
 const all=Object.values(data).flat();
 assert.equal(data.main.length,48);
 assert.equal(data.repeat.length,48);
 assert.ok(all.every(x=>!ids.has(x.id)));
 assert.equal(new Set(all.map(x=>x.key)).size,96);
});

test('changing reference windows does not change generator inputs or choices',()=>{
 const item=read('outputs/gf10/panel.json').train[0];
 const input=read(item.dir+'/project.json').input,plan=read(item.dir+'/plan.json');
 const planB=structuredClone(input);
 planB.fixed=blank(input).doors;
 Object.assign(planB,{composition:'open',rhythm:'paired',order:'entry'});
 const scene=sceneFor(input,plan);
 assert.deepEqual(scene,sceneFor(planB,plan));
 const options=menus(lib,blank(input));
 assert.deepEqual(options,menus(lib,blank(planB)));
 for(const group of Object.values(options)){
  assert.ok(group.length>1&&group.length<=12);
  assert.equal(new Set(group.map(x=>JSON.stringify(x.fixed))).size,group.length);
  group.forEach(o=>checkGrid(o.fixed));
 }
});

test('whole-wall movement preserves doors, owners and keeps multi-storey alignment',()=>{
 const win={kind:'window',width:1,u:3,b:1,t:2};
 const door={kind:'entry',width:1,u:1,b:0,t:2};
 const rooms=[1,2].map(floor=>({wall:0,from:0,to:6,floor,id:String(floor),use:'living'}));
 const fixed=[[door,win,{...win,b:4,t:5}]];
 const extra=variants({level:3,rooms},fixed);
 const shifted=extra.find(e=>e.tag==='shift');
 assert.ok(shifted);
 const [d,a,b]=shifted.fixed[0];
 assert.deepEqual(d,door);
 assert.equal(a.u,b.u);
 assert.ok(Math.abs(a.u-3)>.3);
 assert.equal(win.u,3);
 assert.ok(extra.some(e=>e.tag==='split'));
});

test('no moves when opening is already tight',()=>{
 const rooms=[{wall:0,from:0,to:1.2,floor:1,id:'1',use:'living'}];
 const fixed=[[{kind:'window',width:1,u:.6,b:1,t:2}]];
 assert.deepEqual(variants({level:3,rooms},fixed),[]);
});

test('a seed straddling a partition stays with the judge, no derived options',()=>{
 const rooms=[{wall:0,from:0,to:1.2,floor:1,id:'1',use:'living'}];
 const fixed=[[{kind:'window',width:1,u:1.2,b:1,t:2}]];
 assert.deepEqual(variants({level:3,rooms},fixed),[]);
});

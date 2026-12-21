import test from 'node:test';
import assert from 'node:assert/strict';
import {variants} from '../tools/hybrid/fresh/arch35/refine.mjs';

const win=(u,b=.8,width=1)=>({kind:'window',panes:2,b,t:b+1.4,width,u});
const door={kind:'entry',u:3,width:1,b:0,t:2.1,panes:1};
function scene(openings,end=6){
 const zones=[1,2].map(floor=>({wall:0,from:0,to:end,floor,id:'r'+floor,use:'living'}));
 const walls=[{index:0,openings,length:6,margins:[.45,.45]}];
 const h={walls,detail:{minCell:.08},r:{axisTolerance:.01,pier:.38,corner:.45},c:{entryGap:0,level:3,floors:2}};
 return variants(h,{zones});
}
test('3.5 · фиксация первой, меняются только окна одной комнаты и совпавшая ось выше',()=>{
 const row=[win(.95),door,win(.957,3.8)],copy=structuredClone(row);
 const list=scene(row);
 assert.deepEqual(list[0],{name:'lock',fixed:[copy]});
 assert.ok(list.length>1&&list.length<=12);
 const moved=list.slice(1).map(v=>v.fixed[0]);
 assert.ok(moved.some(([a])=>Math.abs(a.u-1.02)<1e-6&&a.width===1));
 for(const [a,d,b] of moved){
  assert.deepEqual(d,door);
  assert.ok(Math.abs((b.u-a.u)-.007)<1e-8);
  assert.deepEqual({...a,u:row[0].u,width:1},row[0]);
 }
 assert.deepEqual(row,copy);
});
test('3.5 · простенок у входа сохраняет дверь, тесный угол сохраняет комнату',()=>{
 const near=scene([door,win(3.88+0.5)]);
 assert.ok(near.slice(1).some(({fixed:[[d,w]]})=>d.u===3&&w.u-w.width/2>=4-1e-6));
 const narrow=scene([win(.95)],1.64);
 assert.ok(narrow.length>1);
 for(const {fixed:[[w]]} of narrow.slice(1)){
  assert.ok(w.u-w.width/2>=.52-1e-6);
  assert.ok(w.u+w.width/2<=1.64-.19+1e-6);
 }
});
test('3.5 · слишком широкий проём сужается, число и высота сохраняются',()=>{
 const [o]=[win(3,.8,3.2)];
 const list=scene([o]);
 assert.ok(list.slice(1).some(({fixed:[[a]]})=>
  a.b===o.b&&a.t===o.t&&a.panes===o.panes&&Math.abs(a.width-1.4/.55)<1e-6));
 assert.equal(scene([win(2)]).length,1);
});

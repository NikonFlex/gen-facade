import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {blank,draw,programs} from '../tools/hybrid/gf10/layout.mjs';
import {checkGrid} from '../tools/hybrid/fresh/arch37/catalogue.mjs';
import {lib} from '../tools/hybrid/gf88/scan.mjs';
import {findRoom} from '../tools/hybrid/gf5/geometry.mjs';

const read=name=>JSON.parse(readFileSync(name+'.json'));
const input=read(read('outputs/gf91/train')[0].dir+'/project').input;
const doors=rows=>rows.map(row=>row.filter(o=>o.kind!=='window'));
test('regeneration ignores all source windows and the winning composition',()=>{
 const scrambled=structuredClone(input);
 scrambled.fixed=doors(input.fixed);
 scrambled.composition='wrong';
 scrambled.order='extra';
 scrambled.rhythm='mixed';
 assert.deepEqual(blank(scrambled),blank(input));
 assert.equal(blank(input).input.fixed,null);
 assert.equal(blank(input).input.decor,null);
});
test('fresh layouts fit rooms and grid, are distinct and never change doors',()=>{
 const plan=blank(input);
 const saved=structuredClone(plan);
 const options=draw(lib,plan);
 assert.deepEqual(plan,saved);
 assert.ok(options.length>=2&&options.length<=20);
 assert.equal(new Set(options.map(o=>JSON.stringify(o.fixed))).size,options.length);
 for(const {fixed,x} of options){
  assert.deepEqual(doors(fixed),doors(input.fixed));
  checkGrid(fixed);
  fixed.forEach((xs,i)=>xs.forEach(o=>findRoom(input.rooms,input.level,i,o)));
  assert.ok(x.length>5&&x.every(Number.isFinite));
 }
});
test('joint axes follow aligned windows in both storeys, preserving exactly three sizes',()=>{
 const win=(u,b)=>({kind:'window',width:1.2,u,b,t:b+1.5,panes:2});
 const shell={level:3,rooms:['living','bedroom','bath'].map((use,i)=>
  ({id:String(i),wall:0,from:i===2?4:0,to:i===2?8:4,floor:i===1?2:1,use}))};
 const fixed=[[win(2,.3),win(2,3.95),{...win(6,1.5),width:.8,t:2.4}]];
 const layout=programs(shell,fixed).find(p=>p.fixed[0][0].width>1.2);
 assert.ok(layout);
 assert.equal(layout.fixed[0][0].width,layout.fixed[0][1].width);
 assert.equal(layout.fixed[0][2].width,.8);
 assert.equal(fixed[0][0].width,1.2);
});
test('a joint increase keeps the bathroom head line and avoids lowering sills',()=>{
 const win=(u,b,width)=>({kind:'window',width,u,b,t:b+1.5,panes:2});
 const shell={level:3.3,rooms:['living','bath'].map((use,i)=>
  ({id:String(i),wall:0,from:i*4,to:i*4+4,floor:1,use}))};
 const fixed=[[win(2,.3,1.2),win(6,1,.8)]];
 const layouts=programs(shell,fixed);
 assert.ok(layouts.some(({fixed:[[a,b]]})=>a.t===1.9&&b.t===2.6));
 assert.ok(layouts.every(p=>p.fixed[0][0].b===.3));
});

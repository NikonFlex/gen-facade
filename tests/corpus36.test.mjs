import test from 'node:test';
import assert from 'node:assert/strict';
import {layout,owners} from '../tools/hybrid/fresh/corpus36/grid.mjs';

const win=(u,width)=>({kind:'window',u,width,b:.83,t:2.32,panes:2});
const list=[win(1.1,1.22),{...win(3,1.22),kind:'entry',b:0},
 win(6,2.31),win(9,1.53),win(12,2.04),{...win(15,1.22),kind:'exit',b:0}];
const house={walls:[{openings:list,index:0}],c:{level:3}};
test('3.6 · сетка размеров и обе двери, исходные данные сохранены',()=>{
 const [fixed]=layout(house);
 assert.equal(fixed[1].width,.9);
 assert.equal(fixed.at(-1).width,1.2);
 assert.equal(list[1].width,1.22);
 const sizes=new Set();
 for(const o of fixed){
  for(const x of [o.u-o.width/2,o.width,o.b,o.t])assert.ok(Math.abs(20*x-Math.round(20*x))<1e-8);
  if(o.kind==='window')sizes.add([o.width,Math.round((o.t-o.b)*20)].join());
 }
 assert.ok(sizes.size<=3);
});
test('3.6 · вылезшее за пределы комнаты окно отклонено',()=>{
 const zones=[{wall:0,from:0,to:1.55,floor:1,id:'1-1'}];
 assert.throws(()=>owners(house,zones),/комнат/);
});

test('3.6 · независимое начало серии с сохранением графика 3.5',async()=>{
 const {schedule}=await import('../tools/hybrid/fresh/arch35/schedule.mjs');
 const slots=[{seed:35100},{seed:35200}];
 assert.deepEqual(schedule(slots,'361000'),[{seed:361000},{seed:361100}]);
 assert.equal(slots[0].seed,35100);
 assert.throws(()=>schedule(slots,'2.5'));
});

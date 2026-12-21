import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyTransfer,totals} from '../tools/hybrid/fresh/arch37/auditFinal.mjs';

function example(){
 const zones=[{id:'room',wall:0,from:0,to:7,floor:1}];
 const walls=[{index:0,openings:[{kind:'window',u:3.025,width:1.55,b:.9,t:2.4}]}];
 const geometry={walls,c:{level:3,rooms:zones},decor:{log:[{id:4,status:'applied'}]}};
 const selected={applied:[4],light:210,lux:{room:210},privateRays:2,rays:{room:2}};
 const light={before:210,after:210,lower:0,points:1,raysBefore:2,raysAfter:2};
 return {geometry,copy:structuredClone(geometry),plan:{zones},selected,light};
}

test('Сетка относится к краям проёма, центр может быть на полушаге',()=>{
 assert.doesNotThrow(()=>verifyTransfer(example()));
 const r=example();
 r.copy.walls[0].openings[0].u+=.05;
 assert.throws(()=>verifyTransfer(r));
 const q=example();
 q.copy.walls[0].openings[0].u=q.geometry.walls[0].openings[0].u=3;
 assert.throws(()=>verifyTransfer(q));
});

test('Запрещена подмена комнаты, деталей и результатов освещения',()=>{
 for(const change of [
  r=>{r.copy.c.rooms[0].id='other';},
  r=>{r.copy.platforms=[{}];},
  r=>{r.copy.decor.log[0].status='skip';},
  r=>{r.light.after++;},
  r=>{r.light.before=r.light.after=0;},
  r=>{r.light.lower++;},
  r=>{r.light.raysAfter++;},
 ]){
  const r=example();
  change(r);
  assert.throws(()=>verifyTransfer(r));
 }
});

test('Три размера на весь дом и не более',()=>{
 const r=example(),row=r.geometry.walls[0].openings;
 for(let i=1;i<=3;i++)row.push({...row[0],t:2.4+i*.2});
 r.copy=structuredClone(r.geometry);
 assert.throws(()=>verifyTransfer(r));
});

test('Ошибки двух размеров одного окна считаются раздельно и совместно',()=>{
 const r={windows:[{center:0,sill:.25,width:.4,height:-.45}],pairs:1,lost:1,
  added:[2],removed:[3],light:{before:200,after:150,points:2,lower:1,raysBefore:2,raysAfter:1}};
 const t=totals({h01:r});
 assert.deepEqual(t.shift_gt_25cm,{center:0,sill:0,width:1,height:1});
 assert.equal(t.large_windows,1);
 assert.equal(t.large_houses,1);
 assert.equal(t.changed_decor,1);
 assert.equal(t.light.down,1);
 assert.equal(t.light.worst_fraction,.25);
});

import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {plots,styles} from '../tools/hybrid/fresh/synth/yard.mjs';
import {compareYards} from '../tools/hybrid/fresh/synth/yardChoice.mjs';
import {yardRays} from '../tools/hybrid/fresh/synth/yardRays.mjs';

const rear={id:'B',bounds:[-6,20,18,27],top:9};
const home=(neighbours=[rear],front=0,extra={})=>geometryOnly(lib,{
 plan:'bar',floors:1,width:12,depth:9,grade:0,deck:'none',rooms:[lib.neighbourExample.rooms[0]],
 plot:{front,bounds:[-8,-9,20,19],streets:{front:[0]}},neighbours,...extra
});
const rows=(h,options={},plot=0)=>compareYards(h,plots[plot],styles[0],{day:80,...options});
test('Тень соседа на неизменной площадке и окна гостиной',()=>{
 const h=home(),withHouse=rows(h),bare=rows(home([]));
 assert.ok(withHouse.some((r,i)=>r.sun<bare[i].sun));
 for(const [i,r] of withHouse.entries()){
  assert.deepEqual(r.plan,bare[i].plan);
  assert.equal(r.sunWithoutNeighbours,bare[i].sun);
  assert.ok(r.sun<=r.sunWithoutNeighbours);
 }
 const living=h.metrics.neighbours.windows.filter(w=>w.room==='R1');
 assert.ok(living.length&&living.every(w=>w.use==='living'&&w.sector==='S'&&w.azimuth===180&&w.first.id==='B'));
 assert.deepEqual(rows(home()),withHouse);
});
test('Поворот, расхождение азимутов и сосед внутри выбранного двора',()=>{
 const h=home([rear],180);
 assert.deepEqual(rows(h),rows(h,{front:180}));
 assert.ok(rows(h).every(r=>r.sun===r.sunWithoutNeighbours));
 assert.throws(()=>rows(h,{front:0}),/азимут/i);
 assert.throws(()=>rows(home(),{},1),/Сосед/);
});
test('Сдвиг второго этажа оставляет свободным пространство под консолью',()=>{
 const h=home([rear],0,{floors:2,upper:[[2,0],[14,0],[14,9],[2,9]],roof:'gable'});
 const {body}=yardRays(h);
 assert.ok(body([13,1,1],[0,1,-1]));
 assert.equal(body([13,1,1],[0,0,-1]),false);
 assert.equal(body([1,4,1],[0,0,-1]),false);
 assert.ok(rows(h).some(r=>r.sun<r.sunWithoutNeighbours));
});

import * as context29 from '../tools/hybrid/fresh/synth/neighbours.mjs';
test('Фасады соседа следуют четырём граням единственного объёма Three',()=>{
 const {volumes}=home().metrics.neighbours;
 const marks=context29.neighbourFacades(volumes[0]);
 assert.ok(marks.some(m=>m.center[2]>-20)&&marks.some(m=>m.center[2]<-27));
 assert.ok(marks.some(m=>m.center[0]<-6)&&marks.some(m=>m.center[0]>18));
 for(const {center:[x,y,z],size} of marks){
  assert.ok(size.every(v=>Number.isFinite(v)&&v>0));
  assert.ok(x>=-6.02&&x<=18.02&&z>=-27.02&&z<=-19.98&&y<9&&y>volumes[0].bottom);
 }
 assert.deepEqual(context29.neighbourFacades({...volumes[0],top:0}),[]);
});

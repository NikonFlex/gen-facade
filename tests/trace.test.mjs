import test from 'node:test';
import {strict as assert} from 'node:assert';
import {readFileSync} from 'node:fs';
import {project, gapAt, sideAt, prepare, encode, decode} from '../tools/hybrid/fresh/trace.mjs';
import {world,geometry} from '../tools/hybrid/fresh/drawing.mjs';
import {realize} from '../tools/hybrid/fresh/workshop_file.mjs';
const seed=JSON.parse(readFileSync('tools/hybrid/fresh/cottage-trace.json'));
const given={mode:'given',step:3,width:1.2,rule:'fixed'};
const record={changes:[],palette:'pine',profile:'flat'};
const trial={...seed,frame:[10,20,1010,620],top:'N',gaps:[
 ['window',110,20,210,20],['window',1010,120,1010,220],
 ['window',210,620,110,620],['window',10,220,10,120]
]};
test('Все направления. Оси снаружи, длина стены зависит от поворота плана',()=>{
 for(const top of 'NESW'){
  const {rows,info}=project({...trial,top});
  const m=geometry(realize(rows,given,record),info.hip);
  const rotate=([x,y])=>({N:[x,6-y],E:[6-y,10-x],S:[10-x,y],W:[y,x]})[top];
  const points=[[1.5,0],[10,1.5],[1.5,6],[0,1.5]];
  for(const [i,pair] of points.entries()){
   const side='NESW'[('NESW'.indexOf(top)+i)%4];
   const r=rows.find(f=>f.side===side);
   assert.equal(r.windows[0].width,1);
   const p=world(m,side,[r.windows[0].offset,0]).slice(0,2);
   assert.deepEqual(p,rotate(pair));
  }
 }
});
test('Разрывы у края, посередине дома и на смежных сторонах не угадывать',()=>{
 assert.throws(()=>sideAt(trial,[10,20]));
 assert.throws(()=>sideAt(trial,[510,320]));
 assert.throws(()=>gapAt(trial,['window',110,20,10,120]));
 for(const gap of [['window',12,20,50,20],['window',190,20,245,20],['unknown',510,20,610,20]])
  assert.throws(()=>project({...trial,gaps:[...trial.gaps,gap]}));
});
test('Калибровка с растяжением, выход из изображения и превышение листа',()=>{
 for(const patch of [{top:'X'},{size:[16000,6000]},{frame:[-1,20,1010,620]},
  {pixels:[900,600]},{roof:'cone'},{gaps:[]},{extra:42},{rise:10000}])
  assert.throws(()=>project({...trial,...patch}));
});
test('Семь проёмов в Cottage, для экспорта сохраняются координаты, но не изображение',async()=>{
 const data=project(seed);
 const generated=realize(data.rows,given,record);
 assert.equal(generated.rows.flatMap(r=>r.windows).length,5);
 assert.equal(generated.rows.flatMap(r=>r.doors).length,2);
 const file=encode(await prepare(seed,given),record);
 const out=await decode(JSON.parse(JSON.stringify(file)));
 assert.deepEqual(out.record,record);
 assert.deepEqual(out.trace,seed);
 assert.deepEqual(out.rows,data.rows);
 for(const change of [f=>f.trace.gaps[0][1]++,f=>f.project.rows[0].edge++,f=>f.unknown=2]){
  const bad=structuredClone(file);
  change(bad);await assert.rejects(decode(bad));
 }
});
test('Ввод подписанной ширины удерживает ось и сохраняет исходные точки',()=>{
 const t=structuredClone(seed);
 t.dimensions=[900,null,null,null,null,null,null];
 const out=project(t).marks[0];
 const orig=project(seed).marks[0];
 assert.equal(out.offset,orig.offset);
 assert.equal(out.width,.9);
 assert.equal(out.fromPixels,orig.width);
 assert.deepEqual(t.gaps,seed.gaps);
 for(const width of [-1,0,1.3,8000,'900']){
  t.dimensions[0]=width;assert.throws(()=>project(t));
 }
});

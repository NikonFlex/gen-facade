import test from 'node:test';
import assert from 'node:assert/strict';
import {orient,infill,cover} from '../tools/hybrid/fresh/measured.mjs';

const home={id:'lev3',roof:{width:10,depth:6,eave:3,ridge:5.353}};
const door={id:'D101',kind:'door',width:880,unit:[860,2500],leaf:[820,2040],sill:null,
            assumed_sill:0,side:'E',offset:4920};
test('Север вдоль −Z, локальный X растёт вправо при взгляде снаружи',()=>{
 assert.deepEqual(orient(home,[2,0,1.5]),[6,1.5,-2]);
 assert.deepEqual(orient(home,[10,5,0]),[1,0,-10]);
 assert.deepEqual(orient({...home,id:'lev2'},[2,3,1]),[2,1,-3]);
 const roof=cover(home);
 assert.equal(roof.length,4);
 assert.ok(roof.flat().some(p=>p.join(',')==='3,5.353,-7'));
});
test('Разрыв плана, блок, полотно и фрамуга двери различаются',()=>{
 const parts=infill(door);
 const leaf=parts.find(p=>p.kind==='leaf');
 assert.equal(leaf.w,820);
 assert.equal(leaf.h,2040);
 assert.equal(Math.max(...parts.map(p=>p.r))-Math.min(...parts.map(p=>p.l)),860);
 assert.ok(parts.some(p=>p.kind==='transom'&&p.bottom>2040));
 assert.throws(()=>infill({...door,width:850}));
 assert.throws(()=>infill({...door,assumed_sill:null}));
});
test('Прямоугольные заполнения образуют блок без площадных наложений',()=>{
 for(const item of [door,{...door,kind:'glazed_door',width:1500,unit:[1480,2500],leaf:[1440,2040]},
   {kind:'window',width:900,unit:[900,2000],sill:500},{kind:'window',width:2100,unit:[2100,2100],sill:500}]){
  const parts=infill(item);
  assert.equal(parts.reduce((s,p)=>s+p.w*p.h,0),item.unit[0]*item.unit[1]);
  for(const [i,p] of parts.entries())for(const q of parts.slice(i+1)){
   assert.ok(p.l>=q.r||q.l>=p.r||p.top<=q.bottom||q.top<=p.bottom);
  }
 }
});

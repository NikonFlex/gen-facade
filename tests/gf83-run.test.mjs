import test from 'node:test';
import assert from 'node:assert/strict';
import {rank,isolated,compareControl} from '../tools/hybrid/gf83/run.mjs';

const item=(s,a,exception='none',ok=true)=>({s,a,exception,ok,fields:[]});
test('Nested gates keep old permissions separate. A never overrides S.',()=>{
 const trials=[item(0,100),item(100,100,'none',false),item(50,90),item(100,60,'flow'),
  item(100,80,'trim'),{...item(100,100,'flow'),paint:true}];
 assert.deepEqual(rank(trials),{strict:2,flow:3,trim:4,color:5});
 const old=trials.slice(0,3).map((t,i)=>({...t,label:String(i),hash:'v'+i}));
 compareControl(old,old);
 assert.throws(()=>compareControl(old,[old[0],{...old[1],ok:true},old[2]]));
});
test('Accent must not recolour another zone, including the belt',()=>{
 const geometry=(accent,other)=>({colors:{main:'white',accent},metrics:{finishes:{zones:[
  {wall:0,material:'wood',role:'accent',color:accent,exposed:1},
  {wall:1,material:'wood',role:'accent',color:other,exposed:3},
 ]}}});
 const h=geometry('red','white');
 assert.ok(isolated(h,geometry('tan','white')));
 assert.ok(!isolated(h,geometry('tan','tan')));
 assert.ok(!isolated(h,h));
});

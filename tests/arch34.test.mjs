import test from 'node:test';
import assert from 'node:assert/strict';
import {releaseCheck,conflicts,variant} from '../tools/hybrid/fresh/arch34/audit.mjs';

test('3.4 · квота, отсутствие дублей объёма, честный дефицит',()=>{
 const rows=Array.from({length:24},(_,i)=>({style:i+1,floors:1+i%2,signature:String(i),id:String(i)}));
 releaseCheck(rows);
 assert.throws(()=>releaseCheck(rows.slice(1)));
 for(const patch of [{signature:'1'},{style:2},{floors:3},{floors:2},{id:'1'}]){
  assert.throws(()=>releaseCheck([{...rows[0],...patch},...rows.slice(1)]));
 }
});

test('3.4 · проём на границе 4 м, разные этажи и двери',()=>{
 const zones=[{wall:0,floor:1,from:0,to:4},{wall:0,floor:1,from:4,to:8},
  {wall:0,floor:2,from:0,to:8}];
 const probe=(u,b,kind='window')=>conflicts({c:{level:3},walls:[{index:0,openings:[{u,b,width:1,kind}]}]},zones);
 assert.equal(probe(4,1).length,1);
 assert.equal(probe(4,0,'entry').length,1);
 assert.equal(probe(4,4).length,0);
 assert.equal(probe(3.5,1).length,0);
 assert.equal(probe(8,1).length,1);
});

test('3.4 · не подменять отсутствие контроля нулём',()=>{
 const result=variant(()=>{throw Error('несовместимая кровля')});
 assert.deepEqual(result,{error:'несовместимая кровля'});
 assert.throws(()=>variant(()=>{throw new TypeError('ошибка кода')}));
});

import {select,schedule} from '../tools/hybrid/fresh/arch34/selection.mjs';
import {load} from '../tools/hybrid/fresh/world33/cases.mjs';
import {existsSync} from 'node:fs';
const path=process.env.STUDIO31??'tmp/gf31/site';
test('3.4 · после повтора объёма добираем третьего кандидата', {skip:!existsSync(path+'/index.html')},()=>{
 const {lib}=load(path);
 const seen=[];
 const {attempts}=select(lib,schedule(1),[{signature:'34100'}],(base,seed)=>{
  seen.push(seed);
  return {row:{signature:String(seed),hits:[],applied:[]}};
 });
 assert.deepEqual(seen,[34100,34101,34102,34103]);
 assert.equal(attempts[0].error,'Повтор объёма');
});

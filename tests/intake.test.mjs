import test from 'node:test';
import assert from 'node:assert/strict';
import {begin,record,compareCards,verifyCard} from '../tools/hybrid/fresh/intake.mjs';
const a='a'.repeat(64),b='b'.repeat(64),c='c'.repeat(64);
const fields={ratings:Array(5).fill('accept'),notes:Array(5).fill('Вид 1, группа у входа'),
 decision:'keep',reason:'Одно решение',weak:'Глухой торец',confidence:'mid',repair:'',
 pins:[{sheet:a,x:.2,y:.5},null,null,null,null],known:'no'};
const original={...fields,seen:'yes',document:'Планы и виды',defect:'clear',coverage:[true,true,true],
 pins:[null,null,null,null,null]};
function blind(role='owner'){
 return record(begin(a,role),[a],fields,30000);
}
function complete(role='owner'){
 return record(blind(role),[b,c],original,45000);
}
test('locks first round, exports no file data and accepts a different original order',()=>{
 const first=blind(),snap=structuredClone(first);
 const second=record(first,[c,b],{...original,raw:'image',filename:'a.jpg'},25000);
 assert.deepEqual(first,snap);
 assert.deepEqual(second.answers[0],first.answers[0]);
 assert(!JSON.stringify(second).includes('a.jpg'));
 assert(!('raw' in second.answers[1]));
 assert(!('known' in second.answers[1]));
 assert.throws(()=>record(second,[c,b],original,1000));
 const result=compareCards(complete('architect'),second);
 assert.deepEqual(result.differences,[]);
 assert.deepEqual(result.flags,[]);
 assert.equal(result.admission,'manual');
 assert.equal(result.train,false);
});
test('rejects repeated cards, different materials, partial or modified records',()=>{
 const report=complete();
 assert.throws(()=>compareCards(report,report));
 assert.throws(()=>compareCards(report,blind()));
 assert.throws(()=>compareCards(report,record(blind(),[c],original,1000)));
 assert.throws(()=>compareCards(report,record(record(begin(c,'other'),[c],
  {...fields,pins:original.pins},2000),[a,b],original,1000)));
 assert.throws(()=>record(blind(),[b,b],original,1000));
 assert.throws(()=>record(blind(),[a],original,1000));
 assert.throws(()=>record(blind(),[],original,1000));
 for(const patch of [{stage:'blind'},{train:true},{version:'other'},{id:''}]){
  assert.throws(()=>verifyCard({...report,...patch}));
 }
 report.answers[1].notes[2]='';
 assert.throws(()=>verifyCard(report));
});
test('evidence belongs to this image, changes require location and repair',()=>{
 const change={...original,ratings:['edit',...original.ratings.slice(1)],decision:'edit'};
 const pin={sheet:b,x:0,y:1};
 const vote=(point,re=change.repair)=>record(blind(),[b,c],
  {...change,pins:[point,...original.pins.slice(1)],repair:re},2000);
 assert.throws(()=>vote(pin));
 for(const point of [null,{...pin,sheet:a},{...pin,y:-1},{...pin,x:NaN}]){
  assert.throws(()=>vote(point,'Сместить'));
 }
 const report=vote(pin,'Сместить');
 const result=compareCards(report,complete('architect'));
 assert.deepEqual(result.differences,[1]);
 assert(result.flags.includes('decision')&&result.flags.includes('change'));
});
test('distinct flags for documents, role, time and taste',()=>{
 const other=record(blind(),[b,c],{...original,defect:'conflict',coverage:[true,false,true]},500);
 const result=compareCards(complete(),other);
 assert.deepEqual(result.differences,[]);
 for(const flag of ['document','coverage','no_architect','fast'])assert(result.flags.includes(flag));
 assert(!result.flags.includes('decision'));
});

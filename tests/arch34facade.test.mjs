import test from 'node:test';
import assert from 'node:assert/strict';
import {chooseFacade,rankFacades} from '../tools/hybrid/fresh/arch34/facade.mjs';

const base={name:'Контроль',axes:.5,privateRays:2,light:35,hits:3,outlets:0,offset:.12};

test('3.4 · свет, оси и обзор ограничивают отбор независимо друг от друга',()=>{
 const loss=[{axes:.4},{privateRays:3},{light:34},{light:null}];
 const rows=[base,...loss.map((v,i)=>({...base,axes:.6,light:55,name:'X'+i,...v}))];
 const result=rankFacades(rows);
 assert.equal(result.index,0);
 assert.equal(result.blocked.filter(r=>r.length).length,loss.length);
});

test('3.4 · оси раньше обзора, затем свет и детали, при ничьей первый',()=>{
 const rows=[base,{...base,privateRays:0,light:100},{...base,axes:.7},{...base,axes:.7}];
 assert.equal(rankFacades(rows).index,2);
 const unavailable={...base,axes:null,privateRays:null,light:null};
 assert.equal(rankFacades([{reason:'Отказ'},unavailable,{...unavailable,hits:4}]).index,2);
 assert.throws(()=>rankFacades([{reason:'Нет раскладки'}]),/Нет раскладки/);
});

import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import library from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
const material={color:'#aaaaaa'};
const lib={...library,materials:{brick:material,slats:material},themes:[{
 colors:{main:'#ffffff',roof:'#000000',trim:'#ff0000',accent:'#555555',plinth:'#999999'},accent_trim:'#994411'}]};
const input={plan:'bar',floors:1,width:12,depth:8,grade:0,roof:'gable',theme:0,material:'brick',
 texture:false,decor:{items:[9,30]},deck:'none',plot:{front:0,bounds:[-8,-10,20,20],streets:{front:[0]}}};
const zones=[12,8,12,8].map((to,wall)=>({id:'A',from:0,to,wall,floor:1,use:'bedroom',floorArea:96}));
const plan={zones,floors:[{floor:1,rooms:[{id:'A',use:'bedroom',center:[6,4]}],partitions:[]}]};

test('3.4 · действительные проёмы, запрет подмены вырезом и лучи спальни',()=>{
 const {input:chosen,report}=chooseFacade(lib,input,plan);
 const h=generate(lib,chosen);
 assert.deepEqual(chosen.rooms,zones);
 assert.deepEqual(chosen.roles,['street','side','garden','side']);
 assert.equal(report.candidates.length,7);
 assert.equal(report.selected.axes,null);
 assert.equal(report.selected.windows,h.metrics.windows);
 assert.equal(report.selected.observers,21);
 assert.ok(report.selected.light>0);
 assert.ok(report.selected.light>=report.control.light);
 assert.ok(report.selected.privateRays<=report.control.privateRays);
 assert.ok(chosen.decor.forbid.includes(30));
 assert.ok(!h.decor.parts.some(p=>p.cut));
 assert.throws(()=>chooseFacade(lib,{...input,decor:{required:[30]}},plan),/обязательна/);
});

test('3.4 · дверь вне комнаты останавливает отбор',()=>{
 const split=zones.flatMap(z=>z.wall===0?[{...z,to:6},{...z,from:6}]:[z]);
 assert.throws(()=>chooseFacade(lib,input,{...plan,zones:split}),/пересекает границу комнаты/);
});

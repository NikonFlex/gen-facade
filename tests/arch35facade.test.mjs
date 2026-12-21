import test from 'node:test';
import assert from 'node:assert/strict';
import {measureFacade,rankFacades,chooseFacade} from '../tools/hybrid/fresh/arch35/facade.mjs';
import {chooseFacade as previous} from '../tools/hybrid/fresh/arch34/facade.mjs';
import library from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};

const windowAt=(u,b=.8)=>({kind:'window',u,b,t:b+1.4,width:1});
function sheet(openings){
 return {walls:[{index:0,openings,length:9}],r:{axisTolerance:.01},c:{level:3,floors:2}};
}
test('3.5 · простенки между дверью и окном, углы, пропорции, деление на этажи',()=>{
 const door={kind:'entry',u:2.5,b:0,t:2.2,width:1};
 const o={...windowAt(4),t:1.3};
 const row=measureFacade(sheet([o,door,windowAt(1.02),windowAt(1,3.8)]));
 assert.deepEqual(row.corner,[2,3]);
 assert.deepEqual(row.pier,[1,2]);
 assert.deepEqual(row.aspect,[2,3]);
 assert.deepEqual(row.rhythm,[0,0]);
 assert.equal(row.failRate,3/8);
});
test('3.5 · шаги и контраст простенков учитываются в пределах непрерывного ряда',()=>{
 const row=xs=>measureFacade(sheet(xs.map(x=>windowAt(x))));
 assert.deepEqual(row([1,3,5]).rhythm,[1,1]);
 assert.deepEqual(row([1,3,5.1]).rhythm,[0,1]);
 assert.deepEqual(row([1,3,6]).rhythm,[1,1]);
 assert.equal(row([1,3,5]).mirror,null);
 const door={kind:'entry',u:3,b:0,t:2.2,width:1};
 assert.equal(measureFacade(sheet([windowAt(1),door,windowAt(5)])).mirror,1);
});
const base={axes:.5,light:35,privateRays:2,composition35:{failRate:.1,mirror:.2,rhythm:[1,3]}};
test('3.5 · лучшее соблюдение свода не отменяет защиту 3.4, прежний победитель сохранён',()=>{
 const best={...base,composition35:{...base.composition35,failRate:0}};
 const losses=[{axes:.4},{privateRays:3},{light:34},{light:null}].map(r=>({...best,...r,axes:r.axes??.6}));
 const rows=[base,...losses,{...base,light:60},{...best,light:40}];
 const result=rankFacades(rows);
 assert.equal(result.index,6);
 assert.equal(result.previous,rows[5]);
 assert.equal(result.blocked.filter(r=>r.length).length,losses.length);
});
test('3.5 · при равной доле ошибок ритм предшествует симметрии входа',()=>{
 const row=metrics=>({...base,composition35:{...base.composition35,...metrics}});
 const rows=[base,row({mirror:1}),row({rhythm:[2,3]}),row({rhythm:[2,3],mirror:.3})];
 assert.equal(rankFacades(rows).index,3);
 assert.equal(rankFacades([{reason:'нет'},...rows]).index,4);
 assert.throws(()=>rankFacades([{reason:'нет'}]),/нет/);
});
test('3.5 · отключение нового критерия воспроизводит исходный выбор 3.4',()=>{
 const lib={...library,materials:{brick:{color:'#cccccc'},slats:{color:'#eeeeee'}},
  themes:[{colors:{main:'#dddddd',roof:'#444444',trim:'#555555',accent:'#555555',plinth:'#999999'},accent_trim:'#994411'}]};
 const input={plan:'bar',floors:1,width:11,depth:9,grade:0,roof:'gable',theme:0,material:'brick',
  texture:false,deck:'none',plot:{front:0,bounds:[-8,-10,20,20],streets:{front:[0]}}};
 const zones=[11,9,11,9].map((to,wall)=>({id:'B',from:0,to,wall,floor:1,use:'bedroom',floorArea:99}));
 const plan={zones,floors:[{floor:1,rooms:[{id:'B',use:'bedroom',center:[5.5,4.5]}],partitions:[]}]};
 const {report}=chooseFacade(lib,input,plan);
 const old=previous(lib,input,plan).report.selected;
 assert.equal(report.previous.layout,old.layout);
 assert.equal(report.previous.name,old.name);
 assert.equal(report.selected.composition35.corner[1],report.selected.windows);
 assert.equal(report.candidates.length,7);
});

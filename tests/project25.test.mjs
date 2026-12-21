import test from 'node:test';
import assert from 'node:assert/strict';
import {project24} from '../tools/hybrid/fresh/synth/project24.mjs';
import {lib,geometryOnly} from './gf21-fixtures.mjs';
import {snapshot25,restore25,link25,layout25,garden25,peers25} from '../tools/hybrid/fresh/synth/project25.mjs';

const cards=[{id:'bar-2-1-3',style:3}];
const yard=project24(cards,new URLSearchParams('grade=-1&plot=4&garden=3&day=355&row=0&priority=sun'));
const input={floors:2,fixed:[[]],material:'brick',decor:{items:[146]}};
const camera=[.8,1.57,2];
test('Файл и фрагмент ссылки сохраняют правки и ручной выбор, повтор идемпотентен',()=>{
 const p=snapshot25(input,yard,camera);
 const loaded=restore25(cards,JSON.stringify(p));
 assert.deepEqual(loaded,p);
 assert.deepEqual(restore25(cards,link25(loaded)),p);
 assert.equal(link25(loaded),link25(p));
});
test('Повреждённая карточка не превращается в другой проект',()=>{
 const p=snapshot25(input,yard,camera);
 for(const bad of [{version:9},{yard:{...yard,plot:99}},{input:null},{camera:[1,2,-1]}])
  assert.throws(()=>restore25(cards,JSON.stringify({...p,...bad})));
 assert.throws(()=>restore25(cards,'#gf25=%ff'));
 assert.equal(restore25(cards,link25(p)).yard.plot,4);
});
test('Ручной выбор, приоритет и отсутствие площадок',()=>{
 const rows=[{path:3},{path:1}];
 assert.equal(layout25(rows,{priority:'path'}),1);
 assert.equal(layout25(rows,{priority:'path',row:0}),0);
 assert.throws(()=>layout25([],{priority:'base'}));
 assert.throws(()=>layout25(rows,{row:2}));
});

test('После повтора фиксированные окна и расчёт сада совпадают, отдельный уклон отклонён',()=>{
 const h=geometryOnly(lib,{width:12,depth:9,grade:0,seed:783,plan:'bar',floors:2,deck:'none'});
 const c={...h.c,roles:h.brief.roles,fixed:h.walls.map(w=>w.openings),decor:{items:[146]}};
 const p=snapshot25(c,yard,camera,true);
 const copy=restore25(cards,link25(p));
 const home=geometryOnly(lib,copy.input);
 assert.deepEqual(home.walls.map(w=>w.openings),c.fixed);
 assert.equal(copy.focus,true);
 const result=garden25(home,copy.yard,cards[0]);
 assert.deepEqual(result,garden25(geometryOnly(lib,c),yard,cards[0]));
 assert.equal(result.index,0);
 assert.equal(result.rows[0].plan.terrain.sign,-1);
 assert.throws(()=>garden25(geometryOnly(lib,{...c,grade:1}),yard,cards[0]),/уклон/);
});

test('Сравнение оставляет контур, этажность и режим проёмов',()=>{
 const base={input:{plan:'bar',floors:2},locked:true};
 const options=[base,{...base,locked:false},{...base,input:{plan:'cut',floors:2}},
  {...base,input:{plan:'bar',floors:1}},{...base,style:2}];
 assert.deepEqual(peers25(options,base),[base,options[4]]);
});

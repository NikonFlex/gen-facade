import {test,assert,lib} from './gf21-fixtures.mjs';
import {project24} from '../tools/hybrid/fresh/synth/project24.mjs';
import {edit210,variants210} from '../tools/hybrid/fresh/synth/variants210.mjs';

const catalog={...lib,houses:[{id:'bar-1-0-1',style:1}]};
const base={version:'2.5',camera:[0,1,2],focus:true,
 input:{plan:'bar',width:12,depth:9,grade:0,seed:783,roof:'gable',rise:2,floors:1,deck:'none'},
 yard:project24(catalog.houses,new URLSearchParams())};
const locks=['input.floors','yard.plot'];

test('Повтор даёт три разных решения, каждое открывается отдельно',()=>{
 const before=structuredClone(base);
 const result=variants210(catalog,base,{locks,count:3});
 assert.deepEqual(result,variants210(catalog,base,{locks,count:3}));
 assert.equal(result.variants.length,3);
 assert.equal(result.missing,0);
 const shapes=new Set();
 for(const {project,index} of result.variants){
  assert.equal(project.input.floors,1);
  assert.equal(project.yard.plot,0);
  assert.equal(project.focus,true);
  assert.equal(edit210(catalog,project,{}).index,index);
  shapes.add([project.input.width,project.input.depth,project.yard.grade,project.yard.garden].join());
 }
 assert.equal(shapes.size,3);
 result.variants[0].project.camera[0]=4;
 assert.deepEqual(result.variants[1].project.camera,base.camera);
 assert.deepEqual(base,before);
});

test('Конфликт и ошибки дома или размещения не меняют исходник',()=>{
 const before=structuredClone(base);
 const edit=patch=>edit210(catalog,base,patch,locks);
 assert.throws(()=>edit({input:{floors:2}}),/input.floors/);
 assert.throws(()=>edit({yard:{plot:1}}),/yard.plot/);
 assert.throws(()=>edit({input:{width:0}}),/width/);
 assert.throws(()=>edit({input:{depth:18,width:24}}),/границ|места/);
 assert.throws(()=>edit({yard:{garden:'99'}}),/garden/);
 assert.throws(()=>edit({yard:{row:999}}),/площадк/i);
 assert.throws(()=>edit({input:{grade:1}}),/уклон/);
 assert.throws(()=>variants210(catalog,base,{locks:['yard.plto']}),/yard.plto/);
 assert.deepEqual(base,before);
});

test('Одинаковые постройки и отказы не заполняют недостающие места',()=>{
 const patch={input:{width:11},yard:{garden:'1'}};
 const result=variants210(catalog,base,{count:3,locks,
  patches:[{yard:{day:80}},patch,patch,{input:{floors:2}}]});
 assert.equal(result.missing,2);
 assert.deepEqual(result.variants,[edit210(catalog,base,patch,locks)]);
 assert.deepEqual(result.rejected.map(r=>r.attempt),[0,2,3]);
 assert.match(result.rejected[2].reason,/input.floors/);
 assert.match(result.reason,/1.*3/);
});

test('При фиксации дома меняется только выбранная площадка',()=>{
 const {variants}=variants210(catalog,base,{count:1,locks:Object.keys(base.input).map(k=>'input.'+k),
  patches:[{yard:{row:1}}]});
 assert.equal(variants[0].index,1);
 assert.deepEqual(variants[0].project,{...base,yard:{...base.yard,row:1}});
});

test('Фиксация учитывает неявную ширину и отдельный верхний этаж',()=>{
 const input={plan:'bar',floors:2,grade:0,deck:'none',roof:'flat'};
 const p={...base,input};
 const upper=[[1,1],[10,1],[10,7],[1,7]];
 const next=edit210(catalog,p,{input:{width:lib.defaults.width,upper}},['input.width']).project;
 assert.deepEqual(next.input.upper,upper);
 assert.throws(()=>edit210(catalog,next,{input:{upper:null}},['input.upper']),/Закреплён параметр input.upper/);
});

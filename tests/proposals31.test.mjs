import {test,assert,lib} from './gf21-fixtures.mjs';
import {proposals31} from '../tools/hybrid/fresh/synth/proposals31.mjs';
import {snapshot25,link25,restore25} from '../tools/hybrid/fresh/synth/project25.mjs';
import {project24} from '../tools/hybrid/fresh/synth/project24.mjs';
import {profiles21} from '../tools/hybrid/fresh/synth/styles21.mjs';

const houses=profiles21.flatMap(({id:style})=>Object.keys(lib.plans).flatMap(plan=>
 [1,2].map(floors=>({id:[plan,floors,0,style].join('-'),style,locked:false,
  input:{plan,floors,grid:'clear',secondary:'stone',decor:{items:[90]}}}))));
const catalog={...lib,houses};
const request={style:8,mode:'free',seed:42,budget:100};

test('3.1 · все профили предлагают разные объёмы и участки, проект восстанавливается',()=>{
 for(const {id:style} of profiles21){
  const pool=proposals31(catalog,null,{...request,style});
  assert.equal(pool.length,request.budget);
  assert.equal(new Set(pool.map(p=>p.input.plan)).size,5);
  assert.equal(new Set(pool.map(p=>p.input.floors)).size,2);
  assert.ok(new Set(pool.map(p=>p.yard.plot)).size>=3);
  assert.ok(pool.some(p=>p.input.wings?.length));
  for(const p of pool){
   const source=houses.find(h=>h.id===p.yard.house);
   assert.equal(source.style,style);
   assert.equal(source.input.plan,p.input.plan);
   assert.equal(p.input.grade,0);
   assert.ok(!p.input.fixed&&!p.input.keep?.length);
  }
  assert.deepEqual(restore25(houses,link25(pool[0])),pool[0]);
 }
});

test('3.1 · порядок задан зерном и не зависит от следующей попытки',()=>{
 const run=options=>proposals31(catalog,null,{...request,...options});
 assert.deepEqual(run({budget:6}),run({}).slice(0,6));
 assert.notDeepEqual(run({seed:0}),run({}));
 assert.throws(()=>run({style:25}));
 assert.throws(()=>run({mode:'fixed'}));
 assert.throws(()=>run({budget:-1}));
});

test('3.1 · заданный план не меняется, в том числе при редактировании альтернативы',()=>{
 const input={plan:'bar',floors:2,width:13,depth:9,level:3.1,entryAt:.6,grade:0,deck:'both',
  fixed:[[{u:1.123}],[],[],[]],wings:[{wall:1,depth:3}],keep:[]};
 const base=snapshot25(input,project24(houses,new URLSearchParams()),[0,1,1]);
 const before=structuredClone(base);
 const pool=proposals31(catalog,base,{...request,mode:'fixed'});
 assert.ok(new Set(pool.map(p=>p.input.rise)).size>=3);
 assert.ok(new Set(pool.map(p=>p.input.grid)).size>=2);
 for(const p of pool){
  assert.deepEqual(p.yard,base.yard);
  for(const key in input)assert.deepEqual(p.input[key],input[key]);
 }
 pool[0].input.fixed[0][0].u+=.001;
 assert.deepEqual(base,before);
 assert.deepEqual(pool[1].input.fixed,input.fixed);
});

test('3.1 · смена профиля не отменяет явные запреты, назначения и фиксации',()=>{
 const decor={items:[91],forbid:[116],required:[68],locks:[{id:68}],hearth:{wall:0,u:5},
  overrides:{68:{wall:0}},families:{garden:0}};
 const base=snapshot25({fixed:[[]],decor},project24(houses,new URLSearchParams()),[0,1,1]);
 const [p]=proposals31(catalog,base,{...request,mode:'fixed',budget:1});
 for(const key of ['forbid','required','locks','hearth','overrides','families'])
  assert.deepEqual(p.input.decor[key],decor[key]);
});

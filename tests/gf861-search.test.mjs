import test from 'node:test';
import assert from 'node:assert/strict';
import {read} from '../tools/hybrid/gf88/scan.mjs';
import {grammar,randomDigits,choose,promptFor} from '../tools/hybrid/gf861/grammar.mjs';
import {evaluate,select,windowChange,plasticChange} from '../tools/hybrid/gf861/judge.mjs';
import {budget} from '../tools/hybrid/gf861/search.mjs';

const path='outputs/series441/source/houses/h01/';
const house={id:'dev',outline:'t',project:read(path+'project.json'),plan:read(path+'plan.json')};
const room=house.plan.zones.find(z=>z.use==='living').id;
function valid(light=250,privacy=20,u=1){
 return {ok:true,calls:2,lux:Object.fromEntries(house.plan.zones.map(z=>[z.id,z.use==='living'?light:100])),
  rays201:{bed:privacy},neighbourWindows:[],applied:[11,5],quality:{rhythm:[3,4],aligned:[0,0],failRate:.1},
  windows:[{room,floor:1,wall:0,u,width:1.8}],project:{input:{material:'plaster',roof:'gable',finish:'base'}}};
}
const trial=(slot,result)=>({slot,program:{},result,...evaluate(house,'light',result)});

test('оценка, нули, Парето и два независимых изменения',()=>{
 const a=trial(1,valid()),b=trial(2,valid(260,30,1.3)),c=trial(3,valid(201,40,1.6));
 assert.equal(a.full,true);
 assert.equal(evaluate(house,'classic',a.result).full,true);
 assert.equal(evaluate(house,'modern',a.result).full,false);
 const n=valid();
 n.neighbourWindows=[{use:'bedroom',first:{angle:1},own:false}];
 assert.equal(evaluate(house,'private',n).full,false);
 assert.equal(trial(4,valid(149)).eligible,false);
 assert.equal(trial(5,valid(300,48)).eligible,false);
 assert.equal(trial(6,{ok:false}).score,0);
 assert.ok(windowChange(house,a,b));
 assert.ok(!plasticChange(a,b));
 assert.deepEqual(select(house,'light',[a,b,c]).portfolio,[2]);
 b.result.project.input.roof='hip';
 assert.ok(plasticChange(a,b));
 assert.deepEqual(select(house,'light',[a,b,c]).portfolio,[2,1]);
 assert.deepEqual(select(house,'private',[a,b,c]).front,[1,2]);
 assert.deepEqual(select(house,'light',[]).portfolio,[]);
});

test('бюджет тратится до отказа, дубль платный, десятая попытка запрещена',()=>{
 const bank=budget(house,'light');
 for(let i=0;i<9;i++)bank.attempt({},()=>({ok:false,reason:'x',calls:1}));
 assert.equal(bank.trials.length,9);
 assert.throws(()=>bank.attempt({},()=>valid()));
});

test('общая грамматика не читает результаты и ответ, один проход vs повтор',()=>{
 const g=grammar(house);
 assert.equal(g.length,9);
 assert.ok(g.every(m=>m.programs.length===3));
 assert.deepEqual(g,grammar(house));
 const digits=randomDigits(house);
 assert.equal(new Set(digits).size,3);
 const logits=[999,0,1,3,2,4,8,7,5,6];
 assert.deepEqual(choose(logits,[],3),[6,7,9]);
 assert.deepEqual(choose(logits,[6,9],1),[7]);
 const text=promptFor(house,'Тест',g,[]);
 assert.ok(!text.includes(house.id));
 assert.ok(!text.includes('fixed'));
});

test('DSL отказывает при неизвестном ключе, вместо молчаливой потери',async()=>{
 const {compile}=await import('../tools/hybrid/gf861/engine/index.mjs');
 const {lib}=await import('../tools/hybrid/gf88/scan.mjs');
 const h=structuredClone(house);
 h.doors=h.project.input.fixed.map(row=>row.filter(o=>o.kind!=='window'));
 h.project.input.fixed=null;
 const p=grammar(h)[0].programs[0];
 for(const invalid of [{...p,unknown:1},{...p,roof:{...p.roof,wrong:2}},{...p,style:{...p.style,x:3}}]){
  const r=compile(lib,h,invalid);
  assert.equal(r.calls,0);
  assert.equal(r.diagnostics[0].code,'INVALID_PROGRAM');
 }
});

test('повтор потребляет только логиты строго того же запроса',async()=>{
 const {recorded}=await import('../tools/hybrid/gf861/run.mjs');
 const row={prompt:'выбор',logits:[1,2,3]};
 const read=recorded([row]);
 assert.deepEqual(await read('выбор'),row);
 await assert.rejects(read('выбор'));
 await assert.rejects(recorded([row])('утечка'));
});

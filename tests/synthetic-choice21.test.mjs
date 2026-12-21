import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {front,orders,describeWall,admissible,compare} from '../tools/hybrid/fresh/choice21.mjs';

test('неизвестное не даёт победы, равные и несравнимые остаются',()=>{
 const rows=[[1],[1,2],[3],[1,2],[]].map(ids=>({ids}));
 rows.push({ids:[1,2,3],error:'отказ'});
 assert.deepEqual(front(rows),[1,2,3]);
 assert.deepEqual(front([{error:'ошибка'}]),[]);
 assert.deepEqual(front([{ids:[]}]),[0]);
 assert.deepEqual(orders([3,5]),[[3,5],[5,3]]);
 assert.equal(orders([1,2,3,4]).length,8);
});
test('сдвиг на миллиметр исключает вариант, входная дверь не участвует в ритме окон',()=>{
 const h=geometryOnly(lib,{plan:'bar',deck:'none'}),same=structuredClone(h);
 assert.ok(admissible(h,same));
 same.walls[0].openings[0].u+=.001;
 assert.ok(!admissible(h,same));
 const openings=[1,3,6].map(u=>({u,b:.8,t:2,width:1,kind:'window'}));
 openings.push({u:4,b:0,t:2,width:1,kind:'entry'});
 const r=describeWall({openings},3);
 assert.deepEqual(r[0].steps,[2,3]);
 assert.deepEqual(r[0].ratios,[1.2,1.2,1.2]);
});
test('фиксированный дом не получает панораму, выходы сравниваются по всем стенам',()=>{
 const data={...lib,themes:[{colors:{main:'#eeeeee',trim:'#221122',accent:'#994422',plinth:'#443333',roof:'#333333'}}],materials:{slats:{}}};
 const h=geometryOnly(data,{plan:'bar',deck:'none',theme:0,texture:false,material:'slats'});
 const result=compare(data,h,[30,60]);
 assert.equal(result.rows.length,2);
 for(const r of result.rows){
  assert.deepEqual(r.ids,[60]);
  assert.equal(r.views.length,4);
  assert.ok(r.missing[30].length);
 }
});
test('замена стены не улучшает выполнение привязанных назначений',()=>{
 const rows=[{ids:[5],targets:['5@0']},{ids:[5,11],targets:['5@2','11@0']}];
 assert.deepEqual(front(rows),[1]);
 assert.deepEqual(front(rows,'targets'),[0,1]);
});
test('источники привязаны к фактическому составу всех 24 профилей',async()=>{
 const {literature}=await import('../tools/hybrid/fresh/choice21.mjs');
 const fs=await import('node:fs');
 const data=fs.readFileSync(new URL('../docs/hybrid/gf21/style-literature.tsv',import.meta.url),'utf8');
 const sources=literature(data);
 assert.equal(sources.length,24);
 assert.equal(sources.filter(x=>x.item_support.includes('+')).length,7);
 assert.equal(sources[14].item_support,'+114');
 assert.throws(()=>literature(data.replace('\t30,174\t','\t30,999\t')));
 assert.throws(()=>literature(data.replace('https://','javascript:')));
});

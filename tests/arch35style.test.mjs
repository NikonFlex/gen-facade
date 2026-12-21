import test from 'node:test';
import assert from 'node:assert/strict';
import {styleOptions,evidence} from '../tools/hybrid/fresh/arch35/style.mjs';

const decor={items:[90,64,103,98],forbid:[21,30,35,175]};
const input={plan:'court',roof:'shed',deck:'terrace',decks:[],canopy:true,decor};
const built=(...ids)=>({decor:{log:ids.map(id=>({id,status:'applied',count:1}))}});

test('3.5 · h06 ставит настил перед конкурирующими стойками, не удаляя заявки',()=>{
 const copy=structuredClone(input);
 const [{input:result}]=styleOptions(input,3);
 assert.deepEqual(result.decor.items,[98,90,64,103]);
 assert.deepEqual({...result,decor:input.decor},input);
 assert.deepEqual(input,copy);
 assert.deepEqual(styleOptions(result,3),[]);
 assert.deepEqual(styleOptions({...input,decor:{...decor,forbid:[98]}},3),[]);
});

test('3.5 · участок, несовместимая крыша, навес и новый вырез не заменяют признака дома',()=>{
 for(const id of [1,2,4,6,7,24])assert.deepEqual(styleOptions(input,id),[]);
 assert.deepEqual(styleOptions({...input,canopy:false},12),[]);
 assert.deepEqual(evidence(built(149,156,163,172),6),[]);
 assert.deepEqual(evidence(built(174),1),[]);
 const h=built(98,98,90);
 h.decor.log.push({id:103,status:'skip',count:0});
 assert.deepEqual(evidence(h,3),[98]);
 assert.deepEqual(evidence(h,7),[]);
});

test('3.5 · основной и альтернативный рецепты сравниваются раздельно',()=>{
 const options=styleOptions(input,15);
 assert.equal(options.length,2);
 assert.ok(options.some(o=>o.input.decor.items.includes(8)&&!o.input.decor.items.includes(5)));
 assert.ok(options.some(o=>o.input.decor.items.includes(5)&&!o.input.decor.items.includes(8)));
 assert.deepEqual(evidence(built(5,8,10),15),[8,10]);
 assert.deepEqual(evidence(built(5,8),15),[5]);
});

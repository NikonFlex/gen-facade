import test from 'node:test';
import assert from 'node:assert/strict';
import {orders,extend,consistent,boxes} from '../tools/hybrid/gf826/run.mjs';

test('minimum extra comes before scores, ties use menu order',()=>{
 const d={rows:[{extra:1,rule:5},{extra:0,rule:1},{extra:0,rule:2}]};
 assert.deepEqual(orders(d,[5,1,1]),{direct:[0,1,2],raw:[0,1,2],net:[1,2,0],rule:[2,1,0]});
 assert.throws(()=>orders(d,[0,0,Infinity]));
});
test('link uses only source anchors and touched walls, including skipped shades',()=>{
 const rows=[{features:{},changes:[[1,0]],repair:null,extra:0,rule:1}];
 const parts=[{id:57,wall:0,opening:3},{id:57,wall:0,opening:3}];
 assert.equal(extend(rows,[],[]).length,1);
 const result=extend(rows,[5,57,58],parts);
 assert.deepEqual(result[1].repair.link,{walls:[1],shade:true,pilaster:true,anchors:[[0,3,57]]});
 assert.equal(rows[0].repair,null);
 assert.deepEqual(Object.keys(result[0].features),Object.keys(result[1].features));
});
const part=(id,x,w=1)=>({id,wall:0,opening:0,points:[[x-w/2,1],[x+w/2,2]],z:.1,depth:.02});
const house=(...parts)=>({decor:{parts},walls:[{start:[0,0],end:[5,0],length:5,openings:[{u:2,width:1}]}]});
test('reject drift of one section, overshrink and narrow screen',()=>{
 const base=house(part(5,1),part(6,1));
 assert(consistent(base,house(part(5,1.02,.85),part(6,1.02,.85))));
 assert(!consistent(base,house(part(5,1),part(6,1.04))));
 assert(!consistent(base,house(part(5,1,.75),part(6,1,.75))));
 const shades=house(part(57,2));
 assert(!consistent(shades,house(part(57,2,.97))));
 assert.equal(boxes(house(...[5,6,7,57,58,45].map(i=>part(i,2)))).length,5);
});

import {test} from 'node:test';
import assert from 'node:assert/strict';
import {gap} from '../tools/hybrid/gf861/v3/analysis/gap.mjs';
test('design variety requires a single alternative that changes both axes',()=>{
 const house={plan:{zones:[{id:'room',use:'living'}]}};
 const project=(u,roof)=>({eligible:true,result:{windows:[{room:'room',wall:0,floor:1,u}],project:{input:{roof}},applied:[]}});
 const t=[project(2,'flat'),project(2.2,'shed'),project(3,'flat')];
 assert.equal(gap(house,{trials:t,portfolio:[1]}),'separate');
 t[2].eligible=false;
 assert.equal(gap(house,{trials:t,portfolio:[1]}),'windows');
 t.push(project(3,'shed'));
 assert.equal(gap(house,{trials:t,portfolio:[1,4]}),'pair');
 assert.throws(()=>gap(house,{trials:t,portfolio:[1]}));
});

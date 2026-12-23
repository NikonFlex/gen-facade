import {test} from 'node:test';
import assert from 'node:assert/strict';
import {direction,orders,strip,makeMenu} from '../tools/hybrid/gf833/run.mjs';
test('the shift direction relative to a newly added part matters for the same wall and magnitude',()=>{
 const h={walls:[{openings:[{u:2,width:1,t:2,b:1}]}]};
 const probe={wall:0,left:1.1,right:1.4,bottom:1,top:2,added:true};
 const f=n=>direction(h,{changes:[[0,0]],shifts:[n]},[probe]);
 assert(f(-5).loc_close_added>0);
 assert(f(5).loc_close_added===0);
 assert.equal(f(5).loc_open_added,5);
 assert.equal(direction(h,{changes:[[0,0]],shifts:[5]},[{...probe,added:false}]).loc_free_lost,5);
 assert.deepEqual(strip({ok:true,a:85,hash:'z',reason:'',features:{x:1}}),{features:{x:1}});
});
test('all networks use the same tie break on the same indices',()=>{
 const rows=[{rule:2},{rule:3},{rule:1}],s=[{ok:.5},{ok:.5},{ok:.9}];
 assert.deepEqual(orders(rows,{net:s,old:s,control:s}),{rule:[1,0,2],old:[2,1,0],net:[2,1,0],control:[2,1,0]});
 assert.throws(()=>orders(rows,{net:s,control:s,old:[]}));
});

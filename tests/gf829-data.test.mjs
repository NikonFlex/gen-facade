import test from 'node:test';
import assert from 'node:assert/strict';
import {expandSites,combine,disjoint} from '../tools/hybrid/gf829/data.mjs';

const r={changes:[[0,0]],repair:null,extra:0,features:{x:1},rule:2};
const h={c:{decor:{items:[17]}},walls:[{openings:[{kind:'window'}]}],decor:{parts:[]}};
test('a requested beam may be absent from all original walls',()=>{
 const rows=expandSites(h,[r]);
 assert.equal(rows.length,2);
 assert.deepEqual(rows[1].repair.sites,[]);
 assert.equal(rows[1].rule,3);
 assert.equal(rows[0].repair,null);
 assert(!('cm' in r));
 const fixed={...h,decor:{parts:[{id:17,wall:0}]}};
 assert.equal(expandSites(fixed,[r]).length,1);
});
test('check cache against complete menu and exclude 5 cm',()=>{
 const item={id:'a',key:'k'};
 const rows=expandSites(h,[r]);
 const cache={...item,rows:[{...r,ok:false,reason:'x'},{...r,cm:5,ok:true}],base:{hash:'B'}};
 const replay=(_item,doc)=>({...doc,rows:doc.rows.map(t=>({...t,ok:true})),base:cache.base});
 const out=combine(item,{...item,rows},cache,replay);
 assert.deepEqual(out.rows.map(t=>t.ok),[false,true]);
 assert.throws(()=>combine(item,{...item,rows}, {...cache,rows:[{...r,extra:1}]},replay));
 assert.throws(()=>disjoint([item],[{id:'b',key:'k'}]));
});

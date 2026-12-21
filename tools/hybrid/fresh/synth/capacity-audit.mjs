import assert from 'node:assert/strict';
import {cases,experiment} from './capacity.mjs';

const rows=cases();
assert.equal(rows.length,100);
for(const [i,row] of rows.entries()){
 const r=experiment(row);
 assert.equal(r.accepted+Object.values(r.errors).reduce((a,b)=>a+b,0),100);
 if(row.name.startsWith('no-'))assert.equal(r.accepted,0);
 if(!i)console.log(Object.keys(r).join('\t'));
 console.log([...Object.values(r).slice(0,-1),JSON.stringify(r.errors)].join('\t'));
}

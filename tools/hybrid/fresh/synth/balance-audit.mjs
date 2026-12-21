import {generate} from './core.mjs';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const lib=JSON.parse(readFileSync(process.argv[2])),c=lib.balanceExample;
const out=(...values)=>console.log(values.join('\t'));
const round=v=>v==null?'-':+v.toFixed(7);
out('theme','plain','left','right','minContrast','eligible','selected');
const goal={wall:0,offset:0,minContrast:.05};
const best=generate(lib,{...c,balanceGoal:goal}),{selected,candidates}=best.metrics.finishes.palette;
const test=(theme,bands)=>{
 const h=generate(lib,{...c,theme,bands}),r=h.metrics.balance.walls[0];
 assert.deepEqual(h.walls,best.walls);
 assert.deepEqual(h.metrics.details,best.metrics.details);
 assert.equal(r.windows.offset,0);
 return r.weighted.windows;
};
for(const v of candidates){
 const plain=test(v.id,[]),left=test(v.id,c.bands),right=test(v.id,[{...c.bands[0],from:7,to:11}]);
 assert.ok(Math.abs(plain.offset)<1e-8&&Math.abs(left.offset+right.offset)<1e-8);
 assert.equal(left.offset,v.offset);
 assert.equal(left.minContrast,v.minContrast);
 assert.equal(v.loss!==null,v.minContrast>=goal.minContrast);
 if(v.loss!==null)assert.ok(v.loss>=Math.abs(best.metrics.balance.walls[0].weighted.windows.offset)-1e-9);
 out(v.id,round(plain.offset),round(left.offset),round(right.offset),round(left.minContrast),+!v.reason,+(v.id===selected));
}

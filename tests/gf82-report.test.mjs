import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnostics,summary,validate} from '../tools/hybrid/gf82/report.mjs';
import {score,choose} from '../tools/hybrid/gf82/choice.mjs';
const facts={roofChanged:false,wood:false,contrast:true,covered:true,belt:true,
 hasBelt:false,hasAccent:false,red:false,japanese:false};
const signals={checks:[0,0,0],living:410};
function success(f,fields) {
 const raw={ok:true,facts:{...facts,...f},signals,fields,issues:[],reason:''};
 return {...raw,...score('roof',raw,signals)};
}
const trials=[success({},[]),{ok:false,s:null,a:null,reason:'applied; outlets',issues:[]},
 success({wood:true,hasAccent:true,contrast:false},['input.finish']),
 success({wood:true,hasAccent:true},['input.finish','input.secondary'])];
const job={id:'roof',trials,...choose(trials)};
test('Reasons counted per refused attempt, not per token. Incomplete winner shows search limits',()=>{
 const r=summary([job]);
 assert.equal(r.refused,1);
 assert.equal(r.explained,1);
 assert.equal(r.customer.partial,1);
 assert.equal(r.customer.deltaS,50);
 assert.equal(r.changedByA,1);
 assert.equal(r.customer.applicableA,100);
 assert.ok(diagnostics(job,3).some(x=>x.why.includes('крыш')));
 assert.ok(diagnostics(job,2).some(x=>x.why.includes('0,10')));
 assert.equal(diagnostics(job,1).length,2);
});
test('Unknown causes stay unknown. Picks and scores cannot be edited after selection',()=>{
 const bad=structuredClone(job);
 bad.trials[1].reason+='; ещё неизвестная причина';
 assert.equal(summary([bad]).explained,0);
 validate(job);
 bad.picks.customer=2;
 assert.throws(()=>validate(bad));
 bad.picks.customer=3;
 bad.trials[2].s=90;
 assert.throws(()=>validate(bad));
});
test('Ledger retains one record for each candidate and flags every selected method',async()=>{
 const {ledger}=await import('../tools/hybrid/gf82/report.mjs');
 const lines=ledger([{id:'471-h01',jobs:[job]}]).trimEnd().split('\n');
 assert.equal(lines.length,trials.length+1);
 assert.match(lines[2],/applied; outlets/);
 assert.match(lines[4],/customer/);
 assert.doesNotMatch(lines[2],/customer/);
});

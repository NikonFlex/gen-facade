import {test} from 'node:test';
import assert from 'node:assert/strict';
import {stats,validateAudit} from '../tools/hybrid/gf84/report.mjs';
test('Полная просьба учитывается отдельно от шести рекомендаций',()=>{
 const t={ok:true,s:50,a:100,facts:{wood:true,contrast:false}};
 const doc={id:'a',picks:{prior:0,rise:0,vent:1,tint:2},
  trials:[t,{...t,s:100,a:83},{...t,s:100,facts:{wood:true,contrast:true}}]};
 const r=stats([doc]);
 assert.equal(r.prior.full,0);
 assert.equal(r.vent.full,1);
 assert.equal(r.vent.cleanFull,0);
 assert.deepEqual(r.tint.changed,['a']);
 assert.equal(r.tint.cleanFull,1);
 assert.throws(()=>stats([{...doc,picks:{...doc.picks,tint:0}}]));
});
test('Аудит требует каждый дом один раз и четыре подтверждённых выбора',()=>{
 const r={id:'a',ok:true,replayed:1,selected:4};
 assert.equal(validateAudit(['a'],[r]),1);
 assert.throws(()=>validateAudit(['a','b'],[r,r]));
 assert.throws(()=>validateAudit(['a'],[{...r,selected:3}]));
});

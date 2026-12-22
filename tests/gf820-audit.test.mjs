import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyChoice,attachments} from '../tools/hybrid/gf820/audit.mjs';
test('only the best attempted eligible action counts',()=>{
 const base={s:0,a:80};
 const task={base,actions:[{scale:.75,result:{ok:true,s:100,a:80}},
  {scale:1,result:{ok:true,s:100,a:80}},{scale:1,result:{ok:false}}]};
 const pick={s:100,a:80,idx:1,attempts:[0,1]};
 verifyChoice(task,pick);
 for(const override of [{idx:0},{attempts:[0]},{idx:2,attempts:[2]},{s:50},{attempts:[1,1]}])
  assert.throws(()=>verifyChoice(task,{...pick,...override}));
 verifyChoice(task,{...base,idx:-1,attempts:[2]});
});
test('count each opening only once and reject door attachments',()=>{
 const parts=[0,0,2].map(opening=>({wall:1,id:54,opening}));
 const h={decor:{parts},walls:[{}, {openings:['window','entry','window'].map(kind=>({kind}))}]};
 assert.deepEqual(attachments(h,1,'flowers'),[0,2]);
 parts[0].opening=1;
 assert.throws(()=>attachments(h,1,'flowers'));
});

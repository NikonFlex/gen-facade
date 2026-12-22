import test from 'node:test';
import assert from 'node:assert/strict';
import {checkPick,minimum} from '../tools/hybrid/gf819/audit.mjs';

test('a perfect score never overrides a locked belt or a failed proposal',()=>{
 const row=s=>({scores:{brick:{s}},a:80,ok:true});
 const doc={base:row(30),actions:[{reduce:false,result:row(60),edits:1},
  {reduce:true,result:row(100),edits:3}]};
 const job={job:'brick',allowed:true};
 const pick={attempts:[0,1],idx:1,s:100,a:80,reduce:true};
 checkPick(doc,job,pick);
 assert.throws(()=>checkPick(doc,{...job,allowed:false},pick));
 assert.throws(()=>checkPick(doc,job,{...pick,attempts:[0]}));
 assert.throws(()=>checkPick(doc,job,{...pick,attempts:[1,1]}));
 doc.actions[1].result.ok=false;
 assert.throws(()=>checkPick(doc,job,pick));
});
test('one frame may disappear against an accent despite sufficient mean contrast',()=>{
 const f={zones:[{color:'#000000'}],visible:{borders:[{main:4,parts:[0]},{main:0,parts:[2]}]}};
 const h={colors:{main:'#ffffff',trim:'#000000'},walls:[{openings:[{kind:'window'},{kind:'window'}]}],
  metrics:{finishes:{walls:[f]}}};
 assert.equal(minimum(h,0),0);
 h.walls[0].openings[1].kind='entry';
 assert(minimum(h,0)>.95);
});

import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {groupRow,houseGrammar,controls} from '../tools/hybrid/fresh/grammar32.mjs';

const block=(left,voidId)=>({left,right:left+1,b:0,t:2,voidId});
const windowAt=(u,b=0)=>({kind:'window',u,width:1,b,t:b+2,panes:2});
const house=(openings,floors=2,props={})=>({c:{level:3,floors},r:{axisTolerance:.01},
 walls:[{index:0,openings,...props}]});

test('same boxes and visual group can correspond to one, two or unknown voids',()=>{
 for(const [ids,n] of [[[1,1],1],[[1,2],2],[[null,2],null]]){
  const r=groupRow([block(0,ids[0]),block(1.5,ids[1])],.5);
  assert.equal(r.voids,n);
  assert.deepEqual(r.sizes,[2]);
  assert.deepEqual(r.gaps,[.5]);
  assert.deepEqual(r.steps,[1.5]);
  assert.equal(r.boxes[1].aspect,.5);
  assert.equal(r.groups[0].axis,1.25);
 }
});
test('scale invariant, ordered, dense chain is not a contrast pair',()=>{
 const row=[block(2.5),block(0),block(1.25)];
 const r=groupRow(row,.25);
 assert.deepEqual(r.sizes,[3]);assert.equal(r.contrast,0);
 assert.equal(groupRow([block(0),block(1.25),block(3)],.5).contrast,2);
 assert.deepEqual(groupRow([block(0),block(1.3)],.25).sizes,[1,1]);
 assert.deepEqual(groupRow([block(0),block(1.3)],.5,[1]).gaps,[null]);
 assert.throws(()=>groupRow([block(0),block(.8)],.5));
 assert.equal(groupRow([block(0),{...block(1.1),b:2,t:3}],.5).gaps[0],null);
});
test('door, wing and missing level cannot create adjacency or axes',()=>{
 const lo=windowAt(1), hi=windowAt(2.5);
 const d={...windowAt(1.75),kind:'entry',width:.25};
 const result=houseGrammar(house([lo,hi,d],1));
 assert.equal(result.windows,2);assert.equal(result.grouped,0);assert.equal(result.axis,null);
 assert.equal(result.pier,null);
 assert.equal(houseGrammar(house([lo,hi],2,{join:{from:1.55,to:1.95,floors:1}})).grouped,0);
 assert.equal(houseGrammar(house([lo,hi])).axis,0);
 assert.equal(houseGrammar(house([d,windowAt(1.75,3)])).axis,0);
});
test('group centre and member axes differ, duplicate matches are forbidden',()=>{
 const lower=[windowAt(1),windowAt(2.4)];
 const r=houseGrammar(house([...lower,windowAt(1.7,3)]));
 assert.equal(r.axis,0);assert.equal(r.groupAxis,1);
 const h=house([...lower,windowAt(1.7,3)]);h.r.axisTolerance=1;
 assert.equal(houseGrammar(h).axis,2/3);
 const tall={...windowAt(1.75),width:.25,t:5,doubleHeight:true};
 const high=houseGrammar(house([tall,windowAt(1,3),windowAt(2.5,3)]));
 assert.equal(high.windows,3);assert.equal(high.grouped,0);assert.equal(high.axis,0);
});
test('archival rows stay separate from physically identified openings',()=>{
 const data=JSON.parse(readFileSync('docs/hybrid/gf32/grammar-controls.json'));
 const audit=controls(data);
 assert.equal(audit.rows.length,6);assert.equal(audit.offsets.length,5);
 assert.equal(audit.rows.every(r=>r.voids===null),true);
 assert.equal(audit.rows[0].sizes.join(','),'2,3');
 assert.throws(()=>controls({...data,train:true}));
});
test('barriers refer to the supplied left-to-right sequence',()=>{
 assert.throws(()=>groupRow([block(1.2),block(0)],.5,[1]));
 assert.throws(()=>groupRow([block(0),block(1.2)],.5,[2]));
});
test('two levels of two-pane units on one axis count as two windows',()=>{
 // Abstract test inspired by the documented V1 unit. No surveyed offsets or levels.
 const unit=b=>({...windowAt(2,b),width:.85,t:b+1.2});
 const result=houseGrammar(house([unit(.8),unit(3.8)]),.5,true);
 assert.equal(result.windows,2);
 assert.equal(result.axis,1);
 assert.equal(result.grouped,0);
 assert.ok(Math.abs(result.aspect-.85/1.2)<1e-9);
 assert.deepEqual(result.rows.map(row=>row.voids),[1,1]);
});

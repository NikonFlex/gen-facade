import test from 'node:test';
import assert from 'node:assert/strict';
import {read} from '../tools/hybrid/gf88/scan.mjs';
import {levelled,reserve} from '../tools/hybrid/gf11/level.mjs';

test('independent remainder disjoint from both previous panels',()=>{
 const groups=reserve();
 const previous=['gf10','gf11'].flatMap(s=>Object.values(read('outputs/'+s+'/panel.json')).flat());
 const ids=new Set(previous.map(p=>p.id));
 assert.equal(groups.level_main.length,24);
 assert.equal(groups.level_repeat.length,24);
 assert.ok(Object.values(groups).flat().every(p=>!ids.has(p.id)));
});

test('common head relative to the storey, no change to widths or doors',()=>{
 const entry={kind:'entry',u:1,width:1,b:0,t:2};
 const window={kind:'window',u:3,width:1,b:.3,t:2.55};
 const upper={...window,b:4.65,t:5.55};
 const fixed=[[entry,window,upper]];
 const after=levelled(fixed,3.15);
 assert.deepEqual(after,[[entry,window,{...upper,t:5.7}]]);
 assert.equal(upper.t,5.55);
 assert.deepEqual(levelled(after,3.15),after);
 assert.equal(levelled([[{...window,t:2.3}]],3)[0][0].t,2.4);
});

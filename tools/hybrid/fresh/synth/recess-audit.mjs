import assert from 'node:assert/strict';
import {geometryOnly} from './core.mjs';
import lib from './library.json' with {type:'json'};
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-7,x+' != '+y);
function check(c,kind){
 const h=geometryOnly(lib,c),fixed=h.walls.map(w=>w.openings);
 const copy=geometryOnly(lib,{...c,fixed,roles:h.brief.roles});
 assert.deepEqual(copy.walls,h.walls);
 assert.deepEqual(copy.metrics.recesses,h.metrics.recesses);
 for(const {floor,hullArea,items} of h.metrics.recesses){
  const area=items.reduce((s,p)=>s+p.area,0);
  near(area+h.storeys[floor-1].area,hullArea);
  if(c.recess){
   const {left,right,backLeft=left,backRight=right,depth}=c.recess;
   assert.equal(items.length,1);
   const p=items[0];
   near(p.depth,depth);near(p.mouth,right-left);
   near(p.area,(right-left+backRight-backLeft)*depth/2);
   const expected=kind==='bridge'?floor===1?2.2*(right-left)*c.coverRatio:0:
    kind==='stack'&&floor<3?2.2*Math.min(depth,3):0;
   near(p.covered,expected);
   assert.equal(p.crossings.length,Number(kind==='bridge'&&floor===1));
   assert.equal(p.doors.length,kind==='stack'?Number(floor>1):kind==='bridge'&&floor===1?2:0);
  }
  const total=k=>items.reduce((s,p)=>s+p[k].length,0);
  const count=k=>items.filter(p=>p.kind===k).length;
  const cover=items.reduce((s,p)=>s+p.covered,0);
  console.log([kind,c.plan,c.recess?.depth??'-',c.coverRatio??'-',floor,count('corner'),count('recess'),count('complex'),
   area.toFixed(5),cover.toFixed(5),total('doors'),total('crossings')].join('\t'));
 }
}
console.log('case plan depth ratio floor corners recesses complex area covered doors crossings'.split(' ').join('\t'));
for(const plan of Object.keys(lib.plans))check({plan},'source');
check(lib.wingExample,'wings');
for(const depth of [1.5,3,4.5,6]){
 const recess={left:3.6,right:8.4,depth};
 const settings={...lib.recessExample,recess,decks:[]};
 for(const shift of [-1,0,1]){
  const backLeft=3.6+shift,backRight=8.4-shift;
  check({...settings,recess:{...recess,backLeft,backRight}},['flare','straight','taper'][shift+1]);
 }
 const decks=[2,3].map(floor=>({wall:4,u:2.4,floor,span:2.2,projection:3}));
 check({...settings,floors:3,decks},'stack');
 if(depth>=3)for(const coverRatio of [.25,.5,1]){
  check({...lib.recessExample,recess,coverRatio,decks:[{...lib.recessExample.decks[0],u:depth/2}]},'bridge');
 }
}

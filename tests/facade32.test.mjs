import {test,assert,lib} from './gf21-fixtures.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {check31} from '../tools/hybrid/fresh/synth/check31.mjs';
import {minimax} from '../tools/hybrid/fresh/octagon32.mjs';
import {facade,planFacade,measureWall} from '../tools/hybrid/fresh/facade32.mjs';

const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-6,x+' != '+y);
function house(a,b=[],entry=5.5){
 const windows=(xs,l)=>xs.map(u=>({kind:'window',u,width:1,b:.6+l,t:2.4+l,panes:2}));
 const openings=[...windows(a,0),...windows(b,3)];
 if(entry!==null)openings.push({u:entry,b:0,t:2.4,width:1,kind:'entry',panes:1});
 return {c:{level:3,floors:b.length?2:1,entryGap:.7},r:{axisTolerance:.01,pier:.38},
  walls:[{index:0,openings,length:11,margins:[.45,.45]}]};
}
const sample=()=>house([2.48,8.52],[2.88,8.12]);
const q={wall:0,mirror:true,limit:.5};
test('both axes of the supplied wall and exact 20 cm displacement, or no change',()=>{
 const h=sample(),prev=structuredClone(h);
 const r=planFacade(h,q);
 assert.equal(r.status,'moved');near(r.shift,.2);assert.equal(r.count,4);
 [2.68,8.32,2.68,8.32,5.5].forEach((x,i)=>near(r.fixed[0][i].u,x));
 assert.equal(planFacade(h,{...q,limit:.1}).status,'limit');
 assert.equal(planFacade(h,{...q,limit:.2}).status,'moved');
 assert.deepEqual(h,prev);
 assert.equal(planFacade(house([2,9],[2,9]),q).status,'already');
});
test('odd centre, off-centre entry, and impossible symmetry',()=>{
 const h=house([1.5,7],[2,4.2,7],4.5);
 const r=planFacade(h,q);
 assert.equal(r.status,'moved');near(r.fixed[0][3].u,4.5);
 near(r.fixed[0][0].u+r.fixed[0][1].u,9);
 assert.equal(planFacade(house([2],[2.25]),q).status,'conflict');
 assert.equal(planFacade(house([2],[2.25]),{...q,mirror:false}).status,'moved');
 assert.equal(planFacade(house([],[]),q).status,'na');
});
test('unequal row sizes, existing partners, no group merging, reversal and no second row',()=>{
 const h=house([2,8],[4.5,2.005,8.2],null);
 const r=planFacade(h,{...q,mirror:false});
 assert.equal(r.status,'moved');
 near(r.fixed[0][0].u,r.fixed[0][3].u);
 near(r.fixed[0][1].u,r.fixed[0][4].u);
 assert.equal(measureWall(h,0).matched,1);
 assert.equal(planFacade(house([2,3.4],[2,4],null),q).status,'conflict');
 assert.equal(planFacade(house([2,9.2]),q).status,'moved');
 assert.equal(planFacade(house([2,9.2]),{...q,mirror:false}).status,'na');
});
test('signed constraints, self pair and incompatible cycle',()=>{
 const p={x:[2,8,2.4,8.1],lo:[0,0,0,0],hi:[10,10,10,10],
  edges:[[0,1,1,10,10],[2,3,1,10,10],[0,2,-1,0,0],[1,3,-1,0,0]]};
 near(minimax(p).shift,.25);
 assert.equal(minimax({...p,edges:[...p.edges,[0,3,1,9,9]]}),null);
 near(minimax({x:[4],lo:[1],hi:[8],edges:[[0,0,1,10,10]]}).values[0],5);
});
test('studio replay keeps every other wall and the roof',()=>{
 const catalog={...lib,materials:{slats:{}},themes:[{colors:{
  main:'#eeeeee',trim:'#221122',accent:'#994422',plinth:'#443333',roof:'#333333'}}]};
 const input={theme:0,grade:0,plan:'bar',width:11,depth:10,deck:'none',floors:2,
  rhythm:'regular',profile:'tall',composition:'quiet',pitch:2.55,seed:315416,level:3,
  entryAt:.5,span:4,projection:2.5,canopy:false,fold:0,roof:'flat',rise:.4,casing:'plain',
  grid:'thirds',secondary:'slats',finish:'wings',
  wings:[{wall:3,from:1.8,to:8.8,depth:3.5,floors:1,roof:'gable',rise:1.55}]};
 const h=generate(catalog,input),before=check31(h);
 const r=facade(catalog,input,h,q);
 assert.equal(r.status,'moved');near(r.shift,.2);assert.equal(r.count,4);
 assert.deepEqual(r.h.walls.slice(1).map(w=>w.openings),h.walls.slice(1).map(w=>w.openings));
 assert.equal(check31(generate(catalog,JSON.parse(JSON.stringify(r.input))),r.h).signature,before.signature);
 const failed=facade(catalog,input,h,{...q,limit:0});
 assert.equal(failed.h,h);assert.equal(failed.input,input);
});
test('a centre is used once even at a loose diagnostic tolerance',()=>{
 const h=house([2,4],[3],null);
 assert.deepEqual(measureWall(h,0,1.1).pairs,[[0,2]]);
 assert.equal(measureWall(house([],[]),0).mirrorError,null);
});

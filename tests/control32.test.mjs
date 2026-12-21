import {test,assert,lib} from './gf21-fixtures.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {check31} from '../tools/hybrid/fresh/synth/check31.mjs';
import {houseGrammar} from '../tools/hybrid/fresh/grammar32.mjs';
import {choose,planMove,control,prepare} from '../tools/hybrid/fresh/control32.mjs';

const catalog={...lib,materials:{slats:{}},themes:[{colors:{
  main:'#eeeeee',trim:'#221122',accent:'#994422',plinth:'#443333',roof:'#333333'}}]};

const win=(u,b=1,width=1)=>({kind:'window',u,width,b,t:b+1.6,panes:2});
const house=(openings,floors=1,length=10)=>({c:{level:3,floors,entryGap:.7},r:{axisTolerance:.01,pier:.38},
 walls:[{index:0,openings,length,margins:[.45,.45]}]});
const ask=(k,start=0)=>({wall:0,floor:0,start,k});
const near=(x,y)=>assert.ok(Math.abs(x-y)<1e-6,x+' != '+y);
function run(h,q){
 const prev=structuredClone(h);
 const result=planMove(h,q);
 assert.deepEqual(h,prev);
 assert.equal(result.status,'moved');
 const after=house(result.fixed[0],h.c.floors);
 return {row:houseGrammar(after,.5,true).rows[0],us:result.fixed[0].map(o=>o.u),...result};
}
test('exact sizes exclude neighbours on both sides, minimax displacement',()=>{
 const h=house([win(2),win(3.4),win(4.8)]);
 const a=run(h,ask(1,1));
 assert.deepEqual(a.row.sizes,[1,1,1]);near(a.shift,.101);
 const b=run(h,ask(2));
 assert.deepEqual(b.row.sizes,[2,1]);near(b.shift,.0505);
 const c=run(house([win(2),win(4),win(6)]),ask(3));
 assert.deepEqual(c.row.sizes,[3]);near(c.shift,.5);
 assert.equal(planMove(h,ask(3)).status,'already');
});
test('axis uses selected centres, handles a shared tolerance and neighbours',()=>{
 const h=house([win(2),win(3.4),win(2.6,4)],2);
 const q=choose(h,'axis');
 const a=run(h,q);
 near(a.shift,.295);near(a.us[2]-a.us[0],.01);
 assert.ok(a.us[1]>=a.us[0]+1.38-1e-8);
 assert.equal(choose(house([win(2)]),'axis'),null);
 assert.equal(planMove(house([win(2),win(2.01,4)],2),q).status,'already');
});
test('door splits requests, cannot move through entry, preserve unequal widths and minima',()=>{
 const d={...win(3,0),kind:'entry'};
 const h=house([win(1),d,win(5),win(7)]);
 assert.deepEqual(choose(h,2),ask(2,1));
 assert.equal(choose(h,3),null);
 assert.equal(planMove(h,ask(2)).status,'na');
 assert.deepEqual(run(h,ask(2,1)).fixed[0][1],d);
 assert.equal(planMove(house([win(1,1,.7),win(4)]),ask(2)).status,'conflict');
 assert.equal(planMove(house([win(1),win(2.4)],1,3.4),ask(1)).status,'conflict');
 assert.equal(planMove({...h,c:{...h.c,keep:[0]}},ask(1)).status,'na');
});
test('regenerate and replay exact fixed project with same roof, doors and window sizes',()=>{
 const input=prepare({theme:0,grade:0,plan:'bar',deck:'none',width:14,decor:{items:[30]}});
 const h=generate(catalog,input),before=check31(h);
 const res=control(catalog,input,h,choose(h,2));
 assert.equal(res.status,'moved');
 assert.equal(check31(generate(catalog,JSON.parse(JSON.stringify(res.input))),res.h).signature,before.signature);
 const exceptX=m=>m.walls.map(w=>w.openings.map(o=>o.kind==='window'?{...o,u:null}:o));
 assert.deepEqual(exceptX(h),exceptX(res.h));
 assert.deepEqual(control(catalog,input,h,choose(h,2)).input,res.input);
});
test('wing separates windows, fixed requests and unsupported configurations stay untouched',()=>{
 const h=house([win(1.3),win(6)]);
 h.walls[0].join={from:3,to:4,floors:1,top:[[3,3],[4,3]]};
 assert.equal(choose(h,2),null);
 assert.equal(planMove(h,ask(2)).status,'na');
 for(const props of [{fixed:[[]]},{rooms:[{}]}]){
  assert.equal(planMove({...h,c:{...h.c,...props}},ask(1)).status,'na');
 }
 assert.equal(planMove(house([{...win(2),doubleHeight:true}]),ask(1)).status,'na');
});
test('two-window minimax equals half the excess gap for feasible pairs',()=>{
 for(const a of [.76,.8,1,1.3,1.8])for(const b of [.76,.9,1,1.75]){
  for(const gap of [.38,.5,.75,1,2.4]){
   const h=house([win(2,1,a),win(2+(a+b)/2+gap,1,b)]);
   const bound=.5*Math.min(a,b);
   if(gap<=bound)assert.equal(planMove(h,ask(2)).status,'already');
   else near(run(h,ask(2)).shift,(gap-bound)/2);
  }
 }
});
test('full validator rejects a conflict with railing and returns unchanged house',()=>{
 const input=prepare({theme:0,grade:0,plan:'bar',floors:1,width:12,depth:10,deck:'terrace',
  entryAt:.5,span:4,projection:1.6,canopy:true,level:3.15,profile:'tall',composition:'balanced',
  pitch:3.2,seed:522216,decks:[{wall:2,floor:1,u:6,span:4.2,projection:1.8,cover:false}],
  fold:0,roof:'gable',gableForm:'half',rise:2.23,casing:'plain',grid:'thirds',finish:'plain'});
 const h=generate(catalog,input),res=control(catalog,input,h,choose(h,2));
 assert.equal(res.status,'rejected');
 assert.match(res.reason,/Ограждение/);
 assert.equal(res.h,h);
 assert.equal(res.input,input);
});
test('measure locking with no movement separately from movement under lock',async()=>{
 const {study}=await import('../tools/hybrid/fresh/studyControl32.mjs');
 const input={theme:0,grade:0,plan:'bar',deck:'none',width:14,profile:'wide',decor:{items:[30]}};
 const {signature}=check31(generate(catalog,input));
 const {results}=study(catalog,{project:{input},id:1,signature},1);
 const r=results.find(v=>v.status==='moved');
 assert.ok(r);
 assert.equal(r.lock.cuts,true);
 assert.equal(r.move.cuts,false);
 assert.equal(r.decor.cuts,true);
});

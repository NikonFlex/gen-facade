import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {test,assert,lib,geometryOnly} from './gf21-fixtures.mjs';
import {attempts,mirror} from '../tools/hybrid/fresh/synth/audit21.mjs';
import {pin21} from '../tools/hybrid/fresh/synth/core.mjs';

const ids=[5,9,10,37,60,133];
function comparePair(left,right,stats){
 if(isDeepStrictEqual(left.openings,right.openings))stats.openings++;
 if(isDeepStrictEqual(left.parts,right.parts))stats.parts++;
 for(const id of ids){
  const a=left.parts.filter(p=>p[0]===id),b=right.parts.filter(p=>p[0]===id);
  if(!a.length&&!b.length)stats[id].empty++;
  else if(isDeepStrictEqual(a,b))stats[id].matched++;
 }
}

test('gf838 · все зеркальные пары C, включая цвет и отдельный учёт пустых пар',()=>{
 const hash=createHash('sha256'),stats={openings:0,parts:0};
 for(const id of ids)stats[id]={matched:0,empty:0};
 let left,pairs=0;
 for(const {input,decor,name,number} of attempts()){
  const request={...input,decor};
  hash.update(JSON.stringify(request)+'\n');
  if(name!=='left'&&name!=='right')continue;
  const h=geometryOnly(lib,structuredClone(request));
  assert.deepEqual(h.walls[0].openings,input.keep[0].openings);
  if(name==='left')left={number,result:mirror(h,true)};
  else{
   assert.equal(left.number+1,number);
   comparePair(left.result,mirror(h,false),stats);
   pairs++;
   left=null;
  }
 }
 assert.equal(hash.digest('hex'),'7414e18122f6820b77dc2c9aebe9aaf4adb708616b816bdd3a5bd5abeb9f31da');
 assert.equal(pairs,1000);
 assert.deepEqual(stats,{openings:pairs,parts:pairs,...Object.fromEntries(ids.map(id=>
  [id,id===10?{matched:0,empty:pairs}:{matched:pairs,empty:0}]))});
});

const entry={kind:'entry',u:8,width:1.22,b:0,t:2.55,panes:1};
function manual(openings,decor){
 return geometryOnly(lib,{plan:'bar',width:16,deck:'none',keep:[{wall:0,openings}],decor});
}
test('gf830 · вертикальные грани 60 зеркальны с ручной окраской, вставкой и фрамугой',()=>{
 for(const variant of ['regular','glazed','transom']){
  const decor={required:[60],scale:1.25,color:'#873214',material:'wood',wall:0,opening:0};
  const h=manual([{...entry,variant}],decor);
  assert.ok(h.decor.parts.some(p=>p.color===decor.color));
  assert.ok(h.decor.parts.every(p=>p.material==='wood'&&p.opening===0));
  assert.ok(isDeepStrictEqual(mirror(h,true),mirror(h,false)),variant);
 }
});

const lens=h=>h.decor.parts.filter(p=>p.lens);
test('gf834 · одинаковые простенки сохраняют один левый фонарь, 136 остаётся парой',()=>{
 const single=manual([entry],{required:[133]});
 assert.equal(lens(single).length,1);
 assert.ok(lens(single)[0].points.every(([x])=>x<entry.u));
 assert.equal(lens(manual([entry],{required:[136]})).length,2);
});
test('gf834 · выбор 133 отражается и воспроизводится с fixed и фиксацией цвета',()=>{
 const window={kind:'window',u:4,width:1.4,b:.6,t:2.45,panes:2};
 const decor={required:[133],overrides:{133:{scale:.75,color:'#123456',wall:0,opening:1}}};
 const h=manual([window,entry],decor),other=manual([{...window,u:12},entry],decor);
 assert.ok(isDeepStrictEqual(mirror(h,true),mirror(other,false)));
 assert.ok(h.decor.parts.some(p=>p.color==='#123456'));
 const fixed=h.walls.map(w=>w.openings);
 const replay=geometryOnly(lib,{plan:'bar',width:16,deck:'none',fixed,decor:{locks:pin21(h,133)}});
 assert.deepEqual(replay.walls.map(w=>w.openings),fixed);
 assert.deepEqual(replay.decor.parts,h.decor.parts);
});

test('gf834 · вручную закреплённый фонарь остаётся на свободном месте при изменении соседнего окна',()=>{
 const original=manual([entry],{required:[133]});
 const decor={locks:pin21(original,133)};
 const window={kind:'window',u:4,width:1.4,b:.6,t:2.45,panes:2};
 assert.deepEqual(manual([entry,window],decor).decor.parts,original.decor.parts);
 assert.throws(()=>manual([entry,{...window,u:6.5,width:1,panes:1}],decor),/опора|помещается/);
});

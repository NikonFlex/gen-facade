import {test,assert} from './gf21-fixtures.mjs';
import {styles,sizeOf,plantParts} from '../tools/hybrid/fresh/synth/yardGarden.mjs';

test('gf#841 · семь палитр и семь разных наборов растений',()=>{
 assert.equal(styles.length,7);
 assert.equal(new Set(styles.map(p=>p.name)).size,7);
 assert.equal(new Set(styles.map(p=>[...new Set(p.ids)].sort().join())).size,7);
 for(const p of styles){
  for(const color of [p.ground,p.deck,p.path,p.accent])assert.match(color,/^#[0-9a-f]{6}$/i);
  assert.ok(p.ids.every(id=>id>=151&&id<=158||id===172||id===173));
 }
});

test('gf#841 · кроны, цветники и скамья укладываются в зарезервированное место с обеих сторон дома',()=>{
 const h={c:{base:.65}};
 for(const style of styles){
  for(const id of new Set([...style.ids,174])){
   for(const [x,z,s] of [[-5,-16,.75],[12,7,1.25]]){
    const parts=plantParts(h,style,{x,z,s,id});
    const [w,d]=sizeOf(id,s);
    const xs=parts.flatMap(p=>p.points.map(q=>q[0])),zs=parts.flatMap(p=>[p.z,p.z+p.depth]);
    assert.ok(parts.length>1&&parts.every(p=>p.depth>0&&/^#[0-9a-f]{6}$/i.test(p.color)));
    assert.equal(Math.min(...parts.flatMap(p=>p.points.map(q=>q[1]))),-h.c.base);
    assert.ok(xs.every(u=>Math.abs(u-x)<=w/2+1e-8)&&zs.every(v=>Math.abs(v-z)<=d/2+1e-8));
    assert.ok(Math.max(...xs)-Math.min(...xs)>.98*w&&Math.max(...zs)-Math.min(...zs)>.98*d);
   }
  }
 }
});

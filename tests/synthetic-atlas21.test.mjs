import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {available21,geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {catalog21} from '../tools/hybrid/fresh/synth/registry21.mjs';
import {examples21,example21} from '../tools/hybrid/fresh/synth/examples21.mjs';
import {recipe21} from '../tools/hybrid/fresh/synth/editor21.mjs';
const lib=JSON.parse(readFileSync(new URL('../tools/hybrid/fresh/synth/library.json',import.meta.url)));
test('2.1 · все позиции каталога имеют единственный номер, каждый доступный вариант можно воспроизвести',()=>{
 assert.deepEqual(catalog21.map(a=>a[0]),Array.from({length:183},(_,i)=>i+1));
 assert.equal(new Set(available21).size,available21.length);
 assert.deepEqual([...examples21.keys()].sort((a,b)=>a-b),available21);
 for(const id of available21){
  const c=example21(id);
  const a=geometryOnly(lib,c),b=geometryOnly(lib,JSON.parse(JSON.stringify(a.c)));
  assert.ok(a.decor.log.some(r=>r.id===id&&r.status==='applied'),'id '+id);
  assert.deepEqual(a.decor,b.decor);
  assert.deepEqual(a.walls.map(w=>w.openings),geometryOnly(lib,examples21.get(id)).walls.map(w=>w.openings));
 }
});
test('2.1 · профиль уступает запретам и обязательным деталям',()=>{
 const d={forbid:[5],required:[9],items:[8],density:3};
 const next=recipe21(d,{items:[5,9,10]});
 assert.deepEqual(next,{forbid:[5],required:[9],items:[5,9,10],density:3});
 assert.deepEqual(d.items,[8]);
 const h=geometryOnly(lib,{decor:next});
 assert.ok(h.decor.parts.some(p=>p.id===9));
 assert.ok(!h.decor.parts.some(p=>p.id===5));
});
test('2.1 · независимые формы крыши, вырезы и отклонение конфликтующих надстроек',()=>{
 for(const id of [124,125,126,131,132]){
  const h=geometryOnly(lib,example21(id));
  assert.ok(h.decor.rooftop.solids.length>0&&h.decor.rooftop.projection.length>0);
  assert.equal(!!h.decor.rooftop.triangles,id!==131);
 }
 for(const required of [[125,126],[114,125]]){
  assert.throws(()=>geometryOnly(lib,{...example21(125),decor:{required}}),/крыши/);
 }
});
test('2.1 · марш и угловой балкон меняют перила целиком',()=>{
 for(const id of [106,108]){
  const h=geometryOnly(lib,example21(id)),decks=new Set(h.decor.parts.map(p=>p.replacesRail));
  assert.equal(decks.size,2);
  assert.ok(h.platforms.every(p=>!decks.has(p.deck)||!['rail','post'].includes(p.part)));
 }
});
test('Neon · фиксация узлов из нескольких сеток, материалы',async()=>{
 const {pin21}=await import('../tools/hybrid/fresh/synth/core.mjs');
 for(const id of [106,108,124,125,126,131,132]){
  const h=geometryOnly(lib,example21(id));
  const locks=pin21(h,id);
  const a=geometryOnly(lib,{...h.c,decor:{locks,scale:1.2,color:'#ccaaff'}});
  assert.deepEqual(a.decor.parts,h.decor.parts);
  assert.deepEqual(a.decor.rooftop,h.decor.rooftop);
 }
 const c=example21(125);
 assert.throws(()=>geometryOnly(lib,{...c,decor:{required:[125],material:'stone'}}),/материал/i);
 assert.ok(geometryOnly(lib,{...c,decor:{required:[125],material:'zinc'}}).decor.rooftop);
});
test('Neon · четыре ортогональные проекции фонаря и раздельные рамы',()=>{
 const h=geometryOnly(lib,example21(132));
 assert.equal(new Set(h.decor.rooftop.projection.map(p=>p.wall)).size,4);
 const p=geometryOnly(lib,example21(30));
 assert.ok(p.decor.parts.some(q=>q.cut));
 assert.ok(p.decor.parts.every(q=>!(q.cut&&q.glass)));
 assert.ok(p.decor.parts.filter(q=>q.cut).every(q=>q.cut.length===4));
});
test('2.1 · объёмные наличники 2.0 занимают место у козырька и настила',async()=>{
 const {decorate}=await import('../tools/hybrid/fresh/synth/decor21.mjs');
 for(const id of [74,103]){
  const h=geometryOnly(lib,example21(id));
  const p=h.decor.parts.find(q=>q.id===id);
  const x=Math.min(...p.points.map(q=>q[0])),y=Math.min(...p.points.map(q=>q[1]));
  h.metrics.details[p.wall].items[0].parts.push({x,y,width:.1,height:.1,depth:p.z+.1,layer:'frame'});
  assert.throws(()=>decorate(h),/наличник/,String(id));
 }
});
test('Кровля · конёк скрывает обратную сторону узла ниже вершины',()=>{
 for(const id of [124,125,126,131]){
  const h=geometryOnly(lib,example21(id));
  assert.deepEqual([...new Set(h.decor.rooftop.projection.map(p=>p.wall))].sort(),[0,2,3]);
 }
});
test('Кровля · новая палитра не перекрашивает проекции закреплённого узла',async()=>{
 const {pin21}=await import('../tools/hybrid/fresh/synth/core.mjs');
 for(const id of [124,125,126,131,132]){
  const h=geometryOnly(lib,example21(id)),locks=pin21(h,id);
  const a=geometryOnly(lib,{...h.c,colors:{roof:'#126633',main:'#acebbe'},decor:{locks}});
  assert.deepEqual(a.decor.rooftop,h.decor.rooftop);
 }
});
test('сравнение световых параметров оставляет вечер и один прибор',async()=>{
 const {reference21}=await import('../tools/hybrid/fresh/synth/examples21.mjs');
 for(const [id,key] of [[147,'kelvin'],[148,'intensity']]){
  const h=geometryOnly(lib,example21(id)),base=geometryOnly(lib,reference21(id));
  assert.deepEqual(h.decor.parts,base.decor.parts);
  const a={...h.decor.effects},b={...base.decor.effects};
  assert.equal(a.time,'evening');
  assert.notEqual(a[key],b[key]);
  delete a[key];delete b[key];
  assert.deepEqual(a,b);
 }
 assert.equal(reference21(144).decor,null);
});

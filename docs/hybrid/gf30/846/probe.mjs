// Run from the repository root with the archived studio data and Three r160.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {generate} from '../../../../tools/hybrid/fresh/synth/core.mjs';
import {blocked} from '../../../../tools/hybrid/fresh/synth/wings.mjs';

const [data,three]=process.argv.slice(2);
const T=await import(three+'/three.module.js');
assert.equal(T.REVISION,'160');
const read=name=>JSON.parse(readFileSync(data+'/'+name+'.json','utf8'));
const lib=read('catalog'),{cards}=read('houses');
const plans=new Map();
let locked=0,two=0;
for(const {input,locked:fixed} of cards){
 const h=generate(lib,input);
 assert.equal(h.storeys.length,input.floors);
 for(const floor of h.storeys)assert.deepEqual(floor.pts,h.pts);
 plans.set(JSON.stringify(h.pts),h.pts);
 if(fixed)locked++;
 if(input.floors===2)two++;
}
assert.deepEqual([cards.length,two,locked,plans.size],[480,240,240,5]);
console.log({cards:cards.length,two,locked,plans:plans.size});
const {input}=cards.find(c=>c.input.plan==='bar'&&!c.locked&&c.input.floors===1);
const wing={wall:1,from:2,to:6,depth:3,floors:1,roof:'flat',rise:0};
assert.throws(()=>generate(lib,{...input,wings:[wing]}),/ниже основного/);
assert.throws(()=>generate(lib,{...input,upper:[]}),/Неизвестный параметр upper/);
const stepped=generate(lib,{...input,floors:2,wings:[wing]});
assert.equal(stepped.storeys[0].area-stepped.storeys[1].area,12);
const host=stepped.walls[wing.wall];
assert.deepEqual(blocked(host,1,0,0),[2,6]);
assert.equal(blocked(host,stepped.c.level+1,0,0),null);

function meshArea([outside,...holes]){
 const ring=points=>points.slice(0,-1).map(p=>new T.Vector2(...p));
 const shell=ring(outside),voids=holes.map(ring),vertices=[shell,...voids].flat();
 const faces=T.ShapeUtils.triangulateShape(shell,voids);
 return faces.reduce((area,ids)=>{
  const [a,b,c]=ids.map(i=>vertices[i]);
  return area+Math.abs(b.clone().sub(a).cross(c.clone().sub(a)))/2;
 },0);
}
const script=fileURLToPath(new URL('sections.py',import.meta.url));
const result=JSON.parse(execFileSync('python3',[script],{input:JSON.stringify([...plans.values()])}));
for(const {rings,area} of result.parts)assert.ok(Math.abs(meshArea(rings)-area)<1e-8);
assert.ok(result.parts.some(p=>p.rings.length>1));
assert.deepEqual(result.report,{pairs:25,step:16,overhang:16,both:12});
assert.equal(result.parts.length,82);
console.log(result.report,{triangulated:result.parts.length});

// Rebuild the curated gallery from saved studio projects, without sampling new houses.
import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {generate,sheet} from '../synth/core.mjs';
import {outlets} from '../synth/outlets31.mjs';
import {garden25,link25,restore25} from '../synth/project25.mjs';
import {plots,validate} from '../synth/yard.mjs';
import {volumeKey,verifySelection} from '../select30.mjs';

const [catalog,series,out]=process.argv.slice(2);
const lib=JSON.parse(readFileSync(catalog)),{cards}=JSON.parse(readFileSync(series));
const read=file=>readFileSync(new URL(file,import.meta.url),'utf8');
const picks=read('selection.ndjson').trim().split('\n').map(line=>JSON.parse(line));
function contours(h){
 const pts=h.storeys[0].pts;
 const norm=k=>{
  const t=pts.map(p=>p[k]),min=Math.min(...t),size=Math.max(...t)-min;
  return v=>Math.round((v-min)*100/size);
 };
 const x=norm(0),y=norm(1);
 return JSON.stringify(pts.map(p=>[x(p[0]),y(p[1])]));
}
const ids=new Set(),audit=[];
const rows=picks.map(({id,plan,roof,project})=>{
 assert.match(id,/^h\d+-[1-5]$/);
 assert(!ids.has(id),id);
 ids.add(id);
 const hash=link25(project),{input,yard}=restore25(cards,hash);
 const card=cards.find(c=>c.id===yard.house);
 const h=generate(lib,input),garden=garden25(h,yard,card);
 validate(garden.rows[garden.index].plan);
 const svg=sheet(h);
 assert(svg.includes('<svg')&&!/NaN|Infinity/.test(svg),id);
 const applied=[...new Set((h.decor?.log??[]).filter(r=>r.status==='applied').map(r=>r.id))];
 const pipes=outlets(h);
 audit.push({id,applied,pipes,outline:contours(h)});
 const {floors,width,depth,material}=input;
 return {id,key:volumeKey(h),style:card.style,label:card.label,plan,floors,roof,width,depth,
  material:lib.materials[material].title??lib.materialNames[material],plot:plots[yard.plot].name,
  garden:garden.style.name,grade:yard.grade,openings:h.walls.reduce((n,w)=>n+w.openings.length,0),
  href:'../'+hash,image:id+'.webp'};
});
verifySelection(rows);
assert.equal(new Set(audit.map(r=>r.outline)).size,75);
assert.equal(new Set(audit.flatMap(r=>r.applied)).size,120);
assert.equal(audit.filter(r=>r.pipes.length).length,111);
mkdirSync(out,{recursive:true});
writeFileSync(out+'/projects.json',JSON.stringify(rows.map(({key,...row})=>row)));
writeFileSync(out+'/details.json',JSON.stringify(audit));
console.log({houses:rows.length,outlines:new Set(audit.map(r=>r.outline)).size,
 details:new Set(audit.flatMap(r=>r.applied)).size,withOutlets:audit.filter(r=>r.pipes.length).length,
 outlets:audit.flatMap(r=>r.pipes).length});

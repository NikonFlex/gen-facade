// Rebuild the curated gallery from saved studio projects, without sampling new houses.
import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {generate,roofAt,sheet} from '../synth/core.mjs';
import {garden25,link25,restore25} from '../synth/project25.mjs';
import {plots,validate} from '../synth/yard.mjs';
import {volumeKey,verifySelection} from '../select30.mjs';

const [catalog,series,out]=process.argv.slice(2);
const lib=JSON.parse(readFileSync(catalog)),{cards}=JSON.parse(readFileSync(series));
const read=file=>readFileSync(new URL(file,import.meta.url),'utf8');
const picks=read('selection.ndjson').trim().split('\n').map(line=>JSON.parse(line));
const close=(a,b)=>Math.abs(a-b)<1e-6;

// Face-local distances are measured from the beginning of each wall.
// Verify the low edge, channel, hopper and pipe separately for each outlet.
function outlets(h){
 const found=[];
 for(const w of h.walls){
  const parts=h.decor?.parts.filter(p=>p.wall===w.index)??[];
  const byId=id=>parts.filter(p=>p.id===id);
  const block=w.block?h.blocks.find(b=>b.id===w.block):h;
  const [x,y]=w.start,dx=w.end[0]-x,dy=w.end[1]-y;
  const a=x+dx/2,b=y+dy/2,step=.02/w.length;
  const height=(x,y)=>roofAt(block===h?h:block.planes,x,y);
  const edge=height(a,b);
  if(!w.top.every(([,z])=>close(z,edge))||height(a-dy*step,b+dx*step)<=edge)continue;
  const bounds=p=>{
   const xs=p.points.map(q=>q[0]),ys=p.points.map(q=>q[1]);
   const l=Math.min(...xs),r=Math.max(...xs);
   return {l,r,u:(l+r)/2,low:Math.min(...ys),high:Math.max(...ys)};
  };
  const boxes=id=>byId(id).map(bounds);
  for(const pipe of boxes(117).filter(p=>p.high-p.low>1)){
   const hopper=boxes(118).find(p=>close(p.u,pipe.u)&&close(p.low,pipe.high));
   const throat=hopper&&boxes(118).find(p=>close(p.u,pipe.u)&&close(p.low,hopper.high));
   if(!throat||!boxes(119).some(p=>close(p.u,pipe.u)))continue;
   const channel=boxes(116).filter(p=>close(p.low,throat.high));
   const left=channel.find(p=>p.r>throat.l&&p.r<pipe.u);
   const right=channel.find(p=>p.l<throat.r&&p.l>pipe.u);
   if(!left||!right||!close((left.r+right.l)/2,pipe.u))continue;
   if(!boxes(117).some(p=>close(p.u,pipe.u)&&close(p.high,pipe.low)&&p.low<pipe.low))continue;
   found.push({wall:w.index+1,u:+pipe.u.toFixed(3)});
  }
 }
 return found;
}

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

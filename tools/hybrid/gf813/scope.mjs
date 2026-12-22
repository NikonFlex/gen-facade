import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate} from '../fresh/synth/core.mjs';
import {lib,read} from '../gf88/scan.mjs';
import {compareWall} from '../gf810/composition.mjs';
import {root,plan,choices,lines} from './render.mjs';
import {menu,items} from './transfer.mjs';

export const RANGE=30;
export const otherRules=issues=>[...new Set(issues.map(x=>x.rule).filter(x=>!['простенки','шаг осей'].includes(x)))];

export function travel(before,after,{w,ids}){
 const max=Math.max(...ids.map(i=>{
  const a=before.fixed[w][i],b=after.fixed[w][i];
  return Math.abs(a.u-b.u)+Math.abs(a.width-b.width)/2;
 }));
 return +(100*max).toFixed(6);
}

export function prepare(item){
 const {input}=item.project;
 const h=generate(lib,structuredClone(input));
 return lines(input).map(line=>({
  line,h,input,options:(item.split==='transfer'?menu:choices)(item,line)
 }));
}

export function context(prepared,row){
 const {line,h,input,options}=prepared.find(v=>v.line.w===row.wall-1&&v.line.floor===row.floor);
 const next=options.find(v=>v.name===row.name).input;
 const cm=travel(input,next,line);
 const wall=h.walls[line.w];
 const issues=compareWall(wall.openings,next.fixed[line.w],wall,{
  level:h.c.level,floors:h.c.floors,tolerance:h.r.axisTolerance
 });
 const other=otherRules(issues);
 return {cm,other,outside:cm>RANGE,next,line,h};
}

function audit(mode,items){
 const byHouse=Map.groupBy(read(root+mode+'-comparison.json'),r=>r.id);
 const out=[];
 for(const item of items){
  if(!byHouse.has(item.id))continue;
  const prepared=prepare(item);
  for(const row of byHouse.get(item.id)){
   const {cm,other,outside}=context(prepared,row);
   assert.ok(Math.abs(cm-Math.max(...row.target.map(Math.abs)))<1e-5);
   const {id,wall,floor,name}=row;
   out.push({id,wall,floor,name,cm,outside,other,signal:Math.max(...row.match)>=10,
    growth:Math.max(...row.truth)>0});
  }
 }
 assert.equal(out.length,read(root+mode+'-comparison.json').length);
 return out;
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const scope={hold:audit('hold',plan('hold')),menu:audit('menu',plan('menu')),transfer:audit('transfer',items())};
 writeFileSync(root+'scope.json',JSON.stringify(scope));
}

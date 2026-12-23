import assert from 'node:assert/strict';
import {halfProject} from './step.mjs';
import {compareWall} from '../gf810/composition.mjs';
import {screen} from '../gf810/menu.mjs';
import {buildGroups} from '../gf823/catalogue.mjs';
import {features,ruleScore} from '../gf825/features.mjs?half';
import {modes} from '../gf825/run.mjs';
import {extend} from '../gf826/run.mjs';

export function axes(centers,length){
 const inside=centers.map(x=>x<length/2?1:-1);
 const options=[inside,inside.map(x=>-x),centers.map(()=>-1),centers.map(()=>1)];
 return options.filter((a,i)=>options.findIndex(b=>b.join()===a.join())===i);
}

function local(h,wall,items,cache){
 const key=wall.index+'/'+items.map(i=>i.index).join();
 if(cache.has(key))return cache.get(key);
 const {level,floors}=h.c,tolerance=h.r.axisTolerance;
 const dirs=axes(items.map(i=>wall.openings[i.index].u),wall.length);
 const valid=[],reasons=new Set();
 for(const shifts of dirs){
  const next=structuredClone(wall.openings);
  items.forEach(({index},j)=>{
   next[index].width+=.05;
   next[index].u+=shifts[j]*.025;
  });
  const issues=compareWall(wall.openings,next,wall,{level,floors,tolerance});
  if(!issues.length)valid.push(shifts);
  for(const i of issues)reasons.add(i.rule);
 }
 const result={valid,reasons};
 cache.set(key,result);
 return result;
}

function* combinations(groups,i=0){
 if(i===groups.length){yield [];return;}
 for(const group of groups[i].valid){
  for(const rest of combinations(groups,i+1))yield group.concat(rest);
 }
}

export function halfMenu(item,h){
 const {mandatory,aux}=buildGroups(item.project);
 assert(mandatory.length&&aux.length<31);
 const total=1<<aux.length,cache=new Map(),blocked={},variants=[];
 for(let mask=0;mask<total;mask++){
  const picked=mandatory.concat(aux.filter((_,i)=>mask&(1<<i))).flatMap(g=>g.items)
   .sort((a,b)=>a.wall-b.wall||a.index-b.index);
  const changes=picked.map(x=>[x.wall,x.index]),extra=picked.filter(x=>!x.living).length;
  const walls=Object.entries(Object.groupBy(picked,x=>x.wall));
  const groups=walls.map(([w,xs])=>local(h,h.walls[w],xs,cache));
  const issues=new Set(groups.filter(g=>!g.valid.length).flatMap(g=>[...g.reasons]));
  let found=0;
  if(!issues.size)for(const shifts of combinations(groups)){
   const v={cm:5,changes,extra,shifts};
   const failed=screen(h,halfProject(item.project,v));
   if(!failed.length){
    variants.push(v);
    if(++found===3)break;
   }
   for(const issue of failed)issues.add(issue.rule);
  }
  if(!found){
   assert(issues.size);
   const reason=[...issues].join('; ');
   blocked[reason]=(blocked[reason]??0)+1;
  }
 }
 const rows=[];
 for(const v of variants.sort((a,b)=>a.extra-b.extra).slice(0,3)){
  // Gaps use proposed centres. Widths remain original until features adds its 5 cm delta.
  const walls=h.walls.map(w=>({...w,openings:structuredClone(w.openings)}));
  v.changes.forEach(([w,i],j)=>{walls[w].openings[i].u+=v.shifts[j]*.025;});
  const view={...h,walls};
  for(const repair of modes(h,v.changes)){
   const proposal={...v,repair};
   rows.push({...proposal,features:features(view,proposal),rule:ruleScore(view,proposal)});
  }
 }
 return {total,blocked,geometries:variants.length,
  rows:extend(rows,item.project.input.decor?.items??[],h.decor.parts)};
}

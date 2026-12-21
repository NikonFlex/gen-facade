import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import {basePlan,variant,plans23} from './plan23.mjs';
import {profiles21} from './synth/styles21.mjs';
import {proposals} from './showcase22.mjs';
import {checkGeometry} from './bench22/verify.mjs';
import {elevation21} from './synth/core.mjs';
import {mirrorIoU} from './synth/composition.mjs';
import {refine} from './refine23.mjs';
const [catalog,out,baseline]=process.argv.slice(2);
const lib=JSON.parse(readFileSync(catalog));
const prior=baseline?new Map(JSON.parse(readFileSync(baseline)).cards.map(c=>[c.id,c])):null;
mkdirSync(out,{recursive:true});
function measures(h,w){
 const windows=w.openings.filter(o=>o.kind==='window');
 const area=w.top.slice(1).reduce((s,[x,y],i)=>s+(x-w.top[i][0])*(y+w.top[i][1])/2,0);
 const glazed=windows.reduce((sum,o)=>sum+o.width*(o.t-o.b),0);
 const axes=h.composition.walls[w.index].levels[1]?.axes??[];
 const mirror=mirrorIoU(windows,w.length/2);
 return {aligned:axes.filter(a=>a.matched).length,upper:axes.length,mirror:mirror==null?null:Math.round(100*mirror),
  count:windows.length,share:Math.round(1000*glazed/area)/10};
}
function example(base,p,locked){
 const {theme,material}=proposals(p)[0];
 const id=[base.c.plan,base.c.floors,Number(locked),p.id].join('-');
 const {input,h,reason}=prior?refine(lib,base,prior.get(id),p.id):variant(lib,base,{style:p.id,theme,material},locked);
 const {openings}=checkGeometry(h,input);
 const applied=[...new Set(h.decor.log.filter(r=>r.status==='applied').map(r=>r.id))];
 const views=h.walls.map(w=>{
  const svg=elevation21(h,w);
  const file=id+'-'+w.index+'.svg';
  writeFileSync(out+'/'+file,svg);
  return {file,...measures(h,w),box:svg.match(/viewBox="([^"]+)"/)[1].split(' ').map(Number)};
 });
 return {id,input,locked,style:p.id,label:p.label,applied,views,reason,openings};
}
const cards=[];
for(const plan of plans23)for(const floors of [1,2]){
 const base=basePlan(lib,plan,floors);
 for(const lock of [false,true])for(const profile of profiles21){
  try{cards.push(example(base,profile,lock))}catch(e){console.error(plan,floors,lock,profile.id);throw e}
 }
 console.log(plan,floors,cards.length);
}
writeFileSync(out+'/houses.json',JSON.stringify({cards,plans:lib.plans,comparison:!!prior}));
copyFileSync(new URL('plan23.html',import.meta.url),out+'/index.html');

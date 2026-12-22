import assert from 'node:assert/strict';
import {generate} from '../fresh/synth/core.mjs';
import {measureFacade,rules} from '../fresh/arch35/facade.mjs';
import {lib} from '../gf88/scan.mjs';

const eps=1e-6, cm=x=>+(100*x).toFixed(7);
const groups=['corner','pier','aspect'];
const direct=new Map([
 ['Проём пересекает перекрытие или карниз','lintel'],
 ['Отступ от угла','margin'],
 ['Слишком узкий простенок','spacing']
]);
const left=o=>o.u-o.width/2;
const right=o=>o.u+o.width/2;
export const coordinates=p=>p.input.fixed.map(xs=>xs.map(({u,b,t,width})=>[u,b,t,width]));

// The GF8.8 menu preserves wall, floor and opening indices. Use only the
// failing rule's bounds in the feedback, never the next project's audit.
export function faults(fixed,h){
 const out=[], {c,r}=h;
 for(const [i,xs] of fixed.entries()){
  const w=h.walls[i];
  for(const [j,o] of xs.entries()){
   const floor=Math.floor((o.b+eps)/c.level)+1;
   function add(rule,actual,limit,mode,other=null){
    const openings=other===null?[j+1]:[other+1,j+1];
    out.push({rule,mode,wall:i+1,floor,openings,axisCm:cm(o.u),actualCm:cm(actual),
     ceiling:(Math.floor(o.b/c.level)+1)*c.level,
     ratio:rule==='aspect'?limit/o.width:undefined,
     limitCm:cm(limit),shortCm:cm(Math.abs(limit-actual)),length:w.length,
     key:[rule,i+1,...openings].join('/')});
   }
   assert.ok(!o.doubleHeight,'Double height outside GF8.8');
   const ceiling=(Math.floor(o.b/c.level)+1)*c.level;
   if(o.t>ceiling-r.lintel)add('lintel',ceiling-o.t,r.lintel,'above');
   const a=left(o),b=w.length-right(o);
   if(a<w.margins[0]-1e-8)add('margin',a,w.margins[0],'left');
   if(b<w.margins[1]-1e-8)add('margin',b,w.margins[1],'right');
   for(let k=0;k<j;k++){
    const p=xs[k],gap=Math.abs(p.u-o.u)-(o.width+p.width)/2;
    if(gap<r.pier-1e-8&&o.b<p.t+r.pier-1e-8&&p.b<o.t+r.pier-1e-8)
     add('spacing',gap,r.pier,'gap',k);
   }
   const order=xs.map((_,k)=>k).filter(k=>Math.floor((xs[k].b+eps)/c.level)+1===floor)
    .sort((a,b)=>left(xs[a])-left(xs[b]));
   const k=order[order.indexOf(j)-1];
   if(k!==undefined){
    const gap=a-right(xs[k]);
    if(gap+eps<rules.pier_min.min)add('pier',gap,rules.pier_min.min,'gap',k);
   }
   if(o.kind!=='window')continue;
   const edge=Math.min(a,b),bound=rules.window_corner_distance.min;
   if(edge+eps<bound)add('corner',edge,bound,'edge');
   const {min,max}=rules.window_vertical_ru,height=o.t-o.b;
   if(height/o.width+eps<min)add('aspect',height,min*o.width,'short');
   if(height/o.width>max+eps)add('aspect',height,max*o.width,'tall');
  }
 }
 return out;
}

export function report(before,after,reason){
 const count=(arr,name)=>arr.filter(v=>v.rule===name).length;
 if(reason.split('; ').includes('геометрия')){
  const notes=after.filter(v=>groups.includes(v.rule)&&count(after,v.rule)>count(before,v.rule)
   && !before.some(old=>old.key===v.key));
  assert.ok(notes.length,'Unexplained geometry');
  return notes;
 }
 const name=direct.get(reason);
 if(!name)return [];
 const notes=after.filter(v=>v.rule===name);
 assert.ok(notes.length,reason);
 return notes;
}

function measured(p,h){
 const issues=faults(p.input.fixed,h),quality=measureFacade(h);
 for(const rule of groups){
  const [pass,n]=quality[rule];
  assert.equal(issues.filter(v=>v.rule===rule).length,n-pass,rule);
 }
 return issues;
}

export function reporter(project){
 const h=generate(lib,structuredClone(project.input)),before=measured(project,h);
 return (p,result)=>{
  if(result.ok)return result;
  const reason=result.reason;
  const after=reason.split('; ').includes('геометрия')
   ? measured(p,generate(lib,structuredClone(p.input))) : faults(p.input.fixed,h);
  return {...result,notes:report(before,after,reason)};
 };
}

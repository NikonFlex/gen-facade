import {generate,Constraint} from '../synth/core.mjs';
import {profiles21} from '../synth/styles21.mjs';

export function checkFixed(expected,actual){
 const normalize=value=>JSON.stringify(value,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)
  ?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
 if(normalize(expected)!==normalize(actual))throw Error('Изменились закреплённые проёмы');
}
export const score=r=>r.coverage+r.vertical+r.regular;
export function pick(batch,value){
 let best=-1;
 batch.forEach((r,j)=>{if(r&&(best<0||value(r)>value(batch[best])+1e-12))best=j});
 return best;
}
const close=(a,b)=>Math.abs(a-b)<=.001+1e-12;
export function axes(row){
 const [low,high]=[0,1].map(f=>row.filter(o=>Math.floor(o.b/3.2)===f).map(o=>o.u).sort((a,b)=>a-b));
 const vertically=high.filter(x=>low.some(y=>close(x,y))).length;
 let same=0,steps=0;
 for(const floor of [low,high])for(let i=2;i<floor.length;i++){
  steps++;
  if(close(floor[i]-floor[i-1],floor[i-1]-floor[i-2]))same++;
 }
 return [vertically/(high.length||1),same/(steps||1)];
}
export function overlap(row){
 let n=0;
 for(let i=0;i<row.length;i++)for(let j=0;j<i;j++){
  const a=row[i],b=row[j];
  if(Math.abs(a.u-b.u)<(a.width+b.width)/2-1e-9&&Math.max(a.b,b.b)<Math.min(a.t,b.t)-1e-9)n++;
 }
 return n;
}
export function inputFor(i,locked,j){
 const width=9+.08*(i%100),depth=7+.06*Math.floor(i/100);
 const fixed=locked?[width,depth,width,depth].map((len,k)=>[0,1].flatMap(f=>
  (k?[.25,.75]:[.2,.5,.8]).map(x=>{
   const door=k===0&&f===0&&x===.5;
   const shift=k===0&&f===1&&x===.5&&i%2?.1:0;
   return {kind:door?'entry':'window',u:x*len+shift,width:door?1.22:1.4,b:f*3.2+(door?0:.8),t:f*3.2+(door?2.42:2.3),panes:door?1:2};
  }))):null;
 const legacy=j===1||j===3;
 return {plan:'bar',floors:2,level:3.2,width,depth,deck:'none',grade:0,seed:i+1,fixed,
  roof:['gable','gable','hip','flat','flat'][j],composition:legacy?'legacy':'balanced',casing:legacy?'board':'plain',
  decor:{items:[...profiles21[i%24].items]}};
}
export function trial(lib,input,visit){
 const fixed=structuredClone(input.fixed);
 let h;
 try{h=generate(lib,input)}catch(e){if(e instanceof Constraint)return {error:e.message};throw e}
 visit?.(h);
 const rows=h.walls.map(w=>w.openings);
 if(fixed)checkFixed(fixed,rows);
 const [vertical,regular]=axes(rows[0]);
 const log=h.decor.log;
 const ids=[...new Set(log.filter(r=>r.status==='applied').map(r=>r.id))];
 const conflicts=log.filter(r=>r.status==='skip'&&r.reason.startsWith('Пересечение')).length;
 const windows=rows.flat().filter(o=>o.kind==='window');
 const area=windows.reduce((v,o)=>v+(o.t-o.b)*o.width,0)/(2*(input.width+input.depth)*h.eaves);
 return {coverage:ids.length/input.decor.items.length,vertical,regular,conflicts,ids,area,windows:windows.length,
  overlaps:rows.reduce((n,r)=>n+overlap(r),0),skips:log.filter(r=>r.status==='skip').length};
}

// Post-hoc control. Preserve the baseline's IDs and window count, cap log conflicts.
export function restrained(batch){
 const a=batch.find(Boolean);
 if(!a)return -1;
 return pick(batch.map(r=>r&&r.windows===a.windows&&r.conflicts<=a.conflicts&&
  a.ids.every(id=>r.ids.includes(id))?r:null),score);
}

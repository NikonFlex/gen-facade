const eps=1e-8;

export function guard(base,next){
 const errors=[];
 if(!Number.isFinite(next.light)||next.light<base.light-eps)errors.push('свет');
 if(!Number.isFinite(next.privateRays)||next.privateRays>base.privateRays)errors.push('обзор');
 if(base.axes===null?next.axes!==null:!Number.isFinite(next.axes)||next.axes<base.axes-eps)
  errors.push('оси');
 if(base.counts.some((n,i)=>n!==next.counts[i]))errors.push('знаменатели');
 if(base.checks.some((n,i)=>!Number.isInteger(next.checks[i])||next.checks[i]>n))errors.push('геометрия');
 if(base.codes.some(id=>!next.codes.includes(id)))errors.push('детали профиля');
 return errors;
}

export const failures=r=>r.checks.reduce((a,b)=>a+b,0);
export function selectJoint(base,rows){
 const usable=rows.filter(r=>!r.error&&!guard(base,r).length&&failures(r)<failures(base));
 usable.sort((a,b)=>failures(a)-failures(b)||b.light-a.light||a.privateRays-b.privateRays||
  (b.axes??0)-(a.axes??0));
 return usable[0]??base;
}

export function record(name,result,quality,codes){
 const {layout,light,privateRays,axes,applied,windows,floors}=result;
 const pairs=[quality.corner,quality.pier,quality.aspect];
 return {name,layout,light,privateRays,axes,applied,windows,quality,codes,outlets:result.outlets,
  checks:pairs.map(([ok,n])=>n-ok),counts:pairs.map(([,n])=>n),
  lux:Object.fromEntries(floors.flatMap(f=>f.lights.map(p=>[p.id,p.lux]))),
  rays:Object.fromEntries(floors.flatMap(f=>f.sight.map(p=>[p.id,p.clear])))};
}

export function losses(base,next){
 const worse=(key,direction)=>Object.keys(base[key]).filter(k=>
  direction*(base[key][k]-next[key][k])>eps);
 return {light:worse('lux',1),view:worse('rays',-1),
  lost:base.applied.filter(k=>!next.applied.includes(k)),added:next.applied.filter(k=>!base.applied.includes(k))};
}

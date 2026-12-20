import {replay} from './workshop.mjs';

export function pointAt(points,budget){
 return points[Math.max(...Object.keys(points).map(Number).filter(x=>x<=budget))];
}
export function matches(aim,w,tol){
 if(aim===null)return null;
 return Math.max(Math.abs(aim[0]-w.low),Math.abs(aim[1]-w.high))*1000<=tol+1e-6;
}
export function project(data,opts){
 const found=data.trials.filter(c=>['rule','depth','tol','step'].every(k=>c[k]===opts[k]));
 if(found.length!==1)throw Error('Не найден однозначный режим');
 return found[0];
}
export function solution(input,data,spec,k,prefix){
 if(input.source.hash!==data.hash||input.source.options.rule!==spec.rule)
  throw Error('Не совпадает редакция плана или базовое правило');
 const best=pointAt(spec.points,k),last=pointAt(spec.points,Infinity);
 const changes=prefix?last.changes.slice(0,k):best.changes;
 const state=replay(input.rows,input.source.options,changes);
 const cuts=state.rows.flatMap(r=>r.windows.map(w=>({...w,z:r.level*r.pitch})));
 if(cuts.length!==data.aims.length)throw Error('Не совпадает число окон');
 const marks=cuts.map((w,i)=>({...w,aim:data.aims[i],hit:matches(data.aims[i],w,spec.tol)}));
 const hits=marks.filter(w=>w.hit).length;
 if(hits>best.hits||((!prefix||k===last.changes.length)&&hits!==best.hits))
  throw Error('Ошибка подсчёта попаданий');
 return {marks,hits,best,last,record:{changes,profile:'bare',palette:'chalk'}};
}

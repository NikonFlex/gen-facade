import {sheet} from './core.mjs';
import {outlets} from './outlets31.mjs';
import {inspect27} from './study27.mjs';

function finite(value){
 if(typeof value==='number'&&!Number.isFinite(value))throw Error('Неконечное число в геометрии дома');
 if(value&&typeof value==='object')for(const v of Object.values(value))finite(v);
}

function plan(h){
 return [h.storeys.map(s=>[s.floor,s.pts]),h.walls.map(w=>[w.start,w.end,w.floor,w.block])];
}

function signature(h){
 // Openings, finishes, lighting and garden cannot create a new building volume.
 return JSON.stringify([plan(h),h.c.level,h.planes,h.roofForm?.triangles,
  h.blocks.map(b=>b.planes),h.walls.map(w=>w.top)]);
}

function openings(h){
 return h.walls.map(w=>w.openings.map(o=>[o.kind,o.u,o.width,o.b,o.t,o.panes,o.doubleHeight]));
}

function cuts(h){
 // The sheet and the mesh replace some nominal windows with these polygons.
 return (h.decor?.parts??[]).filter(p=>p.cut).map(p=>JSON.stringify([p.wall,p.opening,p.cut])).sort();
}

function checkReference(h,reference){
 for(const [get,name] of [[plan,'контур или стены'],[openings,'проёмы'],[cuts,'вырезы на фасаде']]){
  if(JSON.stringify(get(h))!==JSON.stringify(get(reference)))throw Error('Изменены '+name);
 }
}

function details(h){
 const log=h.decor?.log??[];
 const applied=new Set(log.filter(r=>r.status==='applied').map(r=>r.id));
 for(const id of h.c.decor?.required??[]){
  if(!applied.has(id))throw Error('Не применена обязательная деталь '+id);
 }
 const requested=new Set([...(h.c.decor?.items??[]),...log.map(r=>r.id)]);
 return {applied:[...applied],skipped:[...requested].filter(id=>!applied.has(id))};
}

export function check31(h,reference=null){
 finite([h.storeys,h.planes,h.roofForm,h.walls,h.blocks,h.platforms,h.decor?.parts,h.decor?.rooftop,
  h.metrics.details,h.metrics.finishes?.zones]);
 const all=h.walls.flatMap(w=>w.openings),windows=all.filter(o=>o.kind==='window').length;
 if(!all.some(o=>o.kind==='entry'))throw Error('Нет входа в дом');
 if(!windows)throw Error('Нет окон');
 if(reference)checkReference(h,reference);
 const {joints,supports}=inspect27(h);
 if(joints.some(j=>!j.matches||!j.clear))throw Error('Нарушено примыкание крыла');
 // Only ground floor extensions use the four posts in decks.mjs.
 if(supports.some(s=>h.decks[s.deck].floor===1&&s.status!=='posts'))
  throw Error('Нарушен контакт стойки площадки');
 const svg=sheet(h);
 if(!svg.startsWith('<svg')||!svg.endsWith('</svg>')||/NaN|Infinity|undefined/.test(svg))
  throw Error('Некорректный лист SVG');
 return {outlets:outlets(h).length,...details(h),windows,openings:all.length,signature:signature(h)};
}

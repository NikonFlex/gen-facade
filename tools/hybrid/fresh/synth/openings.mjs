import {floorSlice,sliceGlass} from './openings28.mjs';
import {spacing} from './spacing.mjs';
import {plotSettings,plotReport} from './orientation.mjs';
import {sightlines,sightPlan,snapAxes} from './sightlines.mjs';
import {doorsOn,splitAtDoors} from './decks.mjs';
import {blocked,contactArea,lowerMissing} from './wings.mjs';
import {orderLoss} from './composition.mjs';
// Dimensions in metres. The same cross sections drive SVG, 3D and clear glass area.
import {frame,glassArea,minimumWidth} from './details.mjs';
export {frame};
import {Constraint,requireRule} from './rules.mjs';
import {checkRooms,roomReports,fitRooms,runCut} from './rooms.mjs';
export {Constraint};
const sum=(list,fn)=>list.reduce((v,o)=>v+fn(o),0);
const avg=list=>list.length?sum(list,x=>x)/list.length:null;

const area=o=>o.width*(o.t-o.b);
const lag=(a,k)=>avg(a.slice(k).map((x,i)=>Math.abs(x-a[i])));
const lft=o=>o.u-o.width/2;
const rgt=o=>o.u+o.width/2;
function ratios(m){
 const {wallArea,windowArea,glassArea,exitGlass,openArea,windows,run}=m;
 return {...m,windowRatio:windowArea/wallArea,glassRatio:glassArea/wallArea,
  allGlassRatio:(glassArea+exitGlass)/wallArea,openRatio:openArea/wallArea,
  openToSolid:wallArea>openArea?openArea/(wallArea-openArea):null,frequency:run?10*windows/run:null};
}
function freeGaps(row,length,cuts){
 const result=[];
 let end=0;
 for(const o of [...row,{u:length,width:0}]){
  const next=lft(o);
  for(const [a,b] of cuts){
   if(next<=a||end>=b)continue;
   result.push(Math.max(0,a-end));
   end=Math.min(b,next);
  }
  result.push(next-end);
  end=rgt(o);
 }
 return result;
}
export const measureRow=rowMeasure(null);
function rowMeasure(detail){
 const glass=o=>o[sliceGlass]??glassArea(o,detail);
 return function measure(row,length,level,cut=null,covered=0){
 const ordered=row.slice().sort((a,b)=>a.u-b.u);
 const win=ordered.filter(o=>o.kind==='window');
 const piers=ordered.slice(1).map((o,i)=>lft(o)-rgt(ordered[i]));
 const gaps=cut?freeGaps(ordered,length,cut):ordered.length?[lft(ordered[0]),...piers,length-rgt(ordered.at(-1))]:[length];
 const steps=win.slice(1).map((o,i)=>o.u-win[i].u);
 const exitGlass=sum(ordered.filter(o=>o.kind==='exit'),glass);
 const heights=win.map(o=>o.t);
 const run=cut?sum(gaps,x=>x)+sum(ordered,o=>o.width):length;
 return ratios({run,wallArea:length*level-covered,windows:win.length,openings:row.length,
  windowArea:sum(win,area),glassArea:sum(win,glass),exitGlass,openArea:sum(ordered,area),
  steps,piers,gaps,lag1:lag(piers,1),lag2:lag(piers,2),longestBlank:Math.max(...gaps),
  meanWidth:avg(win.map(o=>o.width)),meanStep:avg(steps),
  headSpan:win.length>1?Math.max(...heights)-Math.min(...heights):null});
}
}
function totals(rows,continued=0){
 const keys=['run','windows','openings','windowArea','glassArea','openArea','exitGlass','wallArea'];
 const stats=Object.fromEntries(keys.map(k=>[k,sum(rows,r=>r[k])]));
 stats.windows-=continued;
 stats.openings-=continued;
 return ratios(stats);
}
function withTop(stat,envelopeArea){
 return {...stat,envelopeArea,windowRatioWithTop:stat.windowArea/envelopeArea,
  openRatioWithTop:stat.openArea/envelopeArea};
}
function floorRow(w,h,i){
 const {c}=h;
 const items=[],j=w.join;
 for(const o of w.openings){
  if(o.doubleHeight)items.push(floorSlice(h,o,i));
  else if(Math.floor(o.b/c.level)===i)items.push(o);
 }
 if(j&&i<j.floors){
  const parts=[[0,j.from],[j.to,w.length]].map(([a,b])=>{
   const row=items.filter(o=>o.u>=a&&o.u<b).map(o=>({...o,u:o.u-a}));
   return rowMeasure(h.detail)(row,b-a,c.level);
  });
  return {...totals(parts),parts,longestBlank:Math.max(...parts.map(p=>p.longestBlank))};
 }
 const zones=j?h.c.rooms.filter(z=>z.wall===w.index&&z.floor===i+1):[];
 const cuts=j?fillZones(zones,w.length).map(z=>runCut(h,w,i*c.level,items,z)).filter(Boolean):[];
 const cut=cuts.length?cuts:null;
 const report=rowMeasure(h.detail)(items,w.length,c.level,cut,contactArea(w,i*c.level,c.level));
 if(cut)report.cut=cut;
 return report;
}
function wallReport(w,h,role){
 const {c}=h;
 const levels=w.floor?[{...floorRow(w,h,w.floor-1),floor:w.floor}]:Array.from({length:w.floors??c.floors},(_,i)=>({...floorRow(w,h,i),floor:i+1}));
 const area=sum(w.top.slice(1).map(([x,y],i)=>(x-w.top[i][0])*(y+w.top[i][1])/2),x=>x);
 const continued=w.openings.filter(o=>o.doubleHeight).length;
 const stats=totals(levels,continued);
 return {...withTop(stats,area-(w.floor===2?w.length*c.level:0)-contactArea(w,0,c.level*c.floors)),role,levels};
}
function wallArea(w,c){
 return w.length*(w.floor?1:w.floors??c.floors)*c.level-contactArea(w,0,c.level*c.floors);
}
export function measureHouse(h){
 const walls=h.walls.map((w,i)=>wallReport(w,h,h.brief?.roles[i]??'unknown'));
 return {...withTop(totals(walls),sum(walls,w=>w.envelopeArea)),walls,
  blocks:(h.blocks??[]).map(b=>({id:b.id,walls:b.walls,...totals(b.walls.map(i=>walls[i]))})),
  rooms:roomReports(h,rowMeasure(h.detail),totals),noWindows:walls.filter(w=>!w.windows).length,blank:walls.filter(w=>!w.openings).length};
}


// Only supporting edges of the entire footprint can face the outside directly.
function exposed(h,w){
 const [x,y]=w.start,[a,b]=w.end;
 return h.storeys[(w.floor??1)-1].pts.every(([u,v])=>(a-x)*(v-y)-(b-y)*(u-x)>=-1e-8);
}
function assumedRoles(h,policy,rng,orientation){
 const roles=h.walls.map(w=>{
  if(!w.index||orientation?.[w.index].streets.length)return 'street';
  return w.start[0]-w.end[0]>w.length*.65?'garden':'side';
 });
 const sides=h.walls.filter(w=>roles[w.index]==='side'&&exposed(h,w)&&!h.decks.some(d=>d.wall===w.index||d.across===w.index)&&!h.c.keep.some(item=>item.wall===w.index)&&!h.c.rooms.some(z=>z?.wall===w.index));
 if(h.c.fixed===null&&sides.length>=2&&rng()<policy.privacy){
  roles[sides[Math.floor(rng()*sides.length)].index]='blank';
 }
 return roles;
}
function roomMap(h,layout){
 const zones=new Map();
 requireRule(Array.isArray(h.c.rooms),'Зоны комнат задаются массивом');
 for(const z of h.c.rooms){
  requireRule(z&&Number.isInteger(z.wall)&&z.wall>=0&&z.wall<h.walls.length,'Нет стены комнаты');
  requireRule(Number.isInteger(z.floor)&&z.floor>=(h.walls[z.wall].floor??1)&&z.floor<=(h.walls[z.wall].floors??h.c.floors),'Нет этажа комнаты');
  requireRule(typeof z.use==='string'&&Object.hasOwn(layout.uses,z.use),'Неизвестный тип комнаты');
  const w=h.walls[z.wall],key=z.wall+'/'+z.floor;
  requireRule([z.from,z.to].every(Number.isFinite)&&z.from>=0&&z.to>z.from&&z.to<=w.length+1e-8,'Комната вне стены');
  if(w.join&&z.floor<=w.join.floors)requireRule(z.to<=w.join.from||z.from>=w.join.to,'Комната пересекает примыкание крыла');
  if(!zones.has(key))zones.set(key,[]);
  const list=zones.get(key);
  requireRule(list.every(p=>p.from>=z.to||z.from>=p.to),'Перекрытие зон комнат');
  list.push(z);
 }
 return zones;
}
function retained(c,walls){
 requireRule(Array.isArray(c.keep),'keep должен быть массивом');
 requireRule(!c.keep.length||c.fixed===null&&c.composition!=='legacy','Выберите один режим закрепления');
 const kept=new Map();
 for(const item of c.keep){
  requireRule(item&&Number.isInteger(item.wall)&&walls[item.wall]&&!kept.has(item.wall)&&Array.isArray(item.openings),'Проверьте стены keep');
  if(item.wall===0)requireRule(item.openings.filter(o=>o?.kind==='entry').length===1,'Нужен один вход на закреплённой стене');
  kept.set(item.wall,item.openings);
 }
 return kept;
}
function brief(h,lib,rng){
 const {c}=h,layout=lib.layout;
 requireRule(typeof c.composition==='string'&&Object.hasOwn(lib.compositions,c.composition),'Неизвестная композиция');
 requireRule(typeof c.order==='string'&&Object.hasOwn(layout.order,c.order),'Неизвестный ориентир');
 requireRule(c.order!=='gable'||c.roof==='gable','Для ориентира нужен фронтон');
 const kept=retained(c,h.walls);
 const policy=lib.compositions[c.composition];
 const zones=roomMap(h,layout);
 requireRule(typeof c.rhythm==='string'&&Object.hasOwn(layout.rhythm,c.rhythm),'Неизвестный ритм');
 const orientation=c.plot!==null?plotSettings(h):null;
 const roles=c.roles??assumedRoles(h,policy,rng,orientation);
 requireRule(Array.isArray(roles)&&roles.length===h.walls.length&&roles.every(r=>typeof r==='string'&&Object.hasOwn(layout.roles,r)),'Проверьте роли всех стен');
 requireRule(roles[0]==='street','У входа задайте улицу');
 requireRule(c.target===null||Number.isFinite(c.target)&&c.target>0&&c.target<1,'Цель окон должна быть между 0 и 1');
 requireRule(c.composition!=='legacy'||c.fixed!==null||!c.entryGap,'Исходная сетка не учитывает отступ от входа');
 requireRule(c.composition!=='legacy'||c.fixed!==null||(!c.rooms.length&&!c.roles&&c.target===null),'Исходная сетка не учитывает роли, зоны и цель');
 for(const d of h.decks)requireRule(roles[d.wall]!=='blank'&&roles[d.across]!=='blank','Площадка требует выход на неглухой стене');
 checkRooms(h,layout,roles,frame);
 for(const z of c.rooms)requireRule(roles[z.wall]!=='blank'||z.optional||layout.uses[z.use].limit===0,'Назначение комнаты противоречит стене без окон');
 const targets=roles.map(role=>({...layout.roles[role],area:layout.roles[role].area*policy.area}));
 if(orientation)for(const [i,t] of targets.entries())t.density*=c.plot.density?.[orientation[i].sector]??1;
 if(c.target!==null){
  const area=sum(h.walls,w=>wallArea(w,c)*targets[w.index].area);
  const factor=c.target*sum(h.walls,w=>wallArea(w,c))/area;
  for(const t of targets)t.area*=factor;
  requireRule(targets.every(t=>t.area<1),'Цель требует заполнения всей стены или больше');
 }
 const rhythm=c.rhythm==='auto'?(rng()<.5?'paired':'regular'):c.rhythm;
 h.brief={roles,assumed:c.roles===null,targets,rhythm};
 if(orientation)h.brief.orientation=orientation;
 return {h,policy,layout,zones,targets,kept};
}
function fillZones(list,length){
 const bands=[];
 let from=0;
 for(const z of (list??[]).slice().sort((a,b)=>a.from-b.from)){
  if(z.from>from)bands.push({from,to:z.from});
  bands.push(z);
  from=z.to;
 }
 if(from<length)bands.push({from,to:length});
 return bands;
}
function segments(ctx,w,f){
 const {h,layout,zones}=ctx;
 const level=h.c.level*f;
 const doors=doorsOn(h,w,f+1).map(d=>({u:d.u,width:h.r.door,b:level,t:level+h.r.doorTop,panes:1,kind:d.kind}));
 const split=z=>splitAtDoors(h,w,f+1,w.margins[0],w.length-w.margins[1],z.sill??layout.uses[z.use]?.sill??h.style.sill);
 const rooms=fillZones(zones.get(w.index+'/'+(f+1)),w.length);
 const raw=rooms.flatMap(z=>split(z).map(([lo,hi])=>({
  lo:Math.max(lo,z.from+h.r.pier/2),hi:Math.min(hi,z.to-h.r.pier/2),
  use:z.use?{...layout.uses[z.use],...z}:null,level
 })));
 const bands=raw.flatMap(band=>{
  const sill=level+(band.use?.sill??h.style.sill);
  const cut=blocked(w,sill,h.r.corner,h.r.roofGap);
  return cut?[{...band,hi:Math.min(band.hi,cut[0])},{...band,lo:Math.max(band.lo,cut[1])}]:[band];
 });
 return {doors,bands};
}
function positions(band,n,width,group){
 const {lo,hi,pier}=band,span=hi-lo;
 const pitch=(span+pier)/n;
 const slack=Math.max(0,pitch-width-pier);
 return Array.from({length:n},(_,i)=>{
  const paired=i%2?-1:(i+1<n?1:0);
  return lo+(i+.5)*pitch-pier/2+paired*slack*group/2;
 });
}
function windows(ctx,band,variant,scale){
 const {h,policy,layout}=ctx,{style,c,r}=h,{use,lo,hi,level,density}=band;
 const panes=use?.panes??style.panes;
 const minWidth=Math.max(layout.minWidth,minimumWidth(h,panes)),span=hi-lo;
 if(span<minWidth||!density||use?.limit===0)return [];
 const ideal=(span+r.corner*2)*density*policy.count*variant.count*(use?.density??1)/c.pitch;
 const minimum=use||span>=layout.minSpan?1:0;
 const n=Math.min(use?.limit??Infinity,Math.max(minimum,Math.round(ideal)),Math.floor((span+r.pier)/(minWidth+r.pier)));
 if(!n)return [];
 const top=use?.head??style.head,low=use?.sill??style.sill;
 const pref=style.width*policy.width*variant.width*scale*(use?.width??1);
 const width=Math.max(minWidth,Math.min(pref,(span-(n-1)*r.pier)/n));
 return positions({...band,pier:r.pier},n,width,variant.group).map(u=>({
  u,width,b:level+low,t:level+top,panes,kind:'window'
 }));
}
// Treat upper balcony rail ends as constraints when aligning otherwise identical rows.
function alignEntry(h,w,row){
 if(w.index||!h.balcony||h.c.rooms.some(z=>!z.wall)||h.c.decks.length)return;
 const lower=row.filter(o=>o.b<h.c.level),upper=row.filter(o=>Math.floor(o.b/h.c.level)===1);
 if(lower.length!==upper.length)return;
 const moved=lower.map((o,i)=>({...o,u:upper[i].u}));
 if(moved.some((o,i)=>(o.kind==='window')!==(upper[i].kind==='window')||
  lft(o)<w.margins[0]||rgt(o)>w.length-w.margins[1]||i&&lft(o)-rgt(moved[i-1])<h.r.pier))return;
 row.splice(0,lower.length,...moved);
}
function proposal(ctx,w,variant,scale){
 if(ctx.kept.has(w.index))return structuredClone(ctx.kept.get(w.index));
 const row=[];
 for(let f=(w.floor??1)-1;f<(w.floors??ctx.h.c.floors);f++){
  const {doors:level,bands}=segments(ctx,w,f);
  for(const band of bands){
   band.density=ctx.targets[w.index].density;
   level.push(...windows(ctx,band,variant,scale));
  }
  for(const z of ctx.zones.get(w.index+'/'+(f+1))??[]){
   const windowsInRoom=level.filter(o=>o.kind==='window'&&lft(o)>=z.from&&rgt(o)<=z.to);
   checkCount(ctx,z,windowsInRoom.length);
  }
  row.push(...level.sort((a,b)=>a.u-b.u));
 }
 alignEntry(ctx.h,w,row);
 return row;
}
function missedAxes(w,c){
 const windows=w.openings.filter(o=>o.kind==='window');
 const upper=windows.filter(o=>o.b>=c.level&&!lowerMissing(w,Math.floor(o.b/c.level),o.u));
 return upper.filter(o=>!w.openings.some(p=>Math.floor(p.b/c.level)===Math.floor(o.b/c.level)-1&&Math.abs(p.u-o.u)<=c.tolerance)).length;
}
// Compare actual edge-to-edge gaps of consecutive pairs against surrounding space.
function groupLoss(row,want){
 if(row.cut)return 0;
 const {gaps,piers}=row;
 const pairs=[];
 for(let i=0;i<piers.length;i+=2){
  const outside=(gaps[i]+gaps[i+2])/2;
  const contrast=(outside-piers[i])/(outside+piers[i]);
  pairs.push(Math.abs(want-contrast));
 }
 return avg(pairs)??0;
}
function roomLoss(ctx,metrics){
 for(const r of metrics.rooms){
  for(const z of r.zones)requireRule(!z.exitGlass||ctx.layout.uses[z.use].allowExit!==false,'Для этой зоны не разрешён выход на площадку');
  const needed=r.zones.some(z=>ctx.layout.uses[z.use].limit!==0);
  requireRule(!needed||r.windows>0,'В комнате нет окон');
 }
 return avg(metrics.rooms.filter(r=>r.error!==null).map(r=>r.error))??0;
}
function evaluate(ctx,metrics){
 const {h,policy,targets,layout}=ctx,{weights}=layout;
 const loss={rooms:roomLoss(ctx,metrics),order:orderLoss(h),area:0,density:0,axis:0,group:0};
 const contrast=h.brief.rhythm==='paired'?layout.pairContrast:0;
 for(const w of h.walls){
  const m=metrics.walls[w.index],target=targets[w.index];
  if(w.index!==0)loss.group+=avg(m.levels.flatMap(row=>row.parts??[row]).map(row=>groupLoss(row,contrast)))*m.run/metrics.run;
  loss.area+=Math.abs(m.windowRatio-target.area)*m.run/metrics.run;
  loss.density+=Math.abs(m.windows-m.run*target.density*policy.count/h.c.pitch)*h.c.pitch/metrics.run;
  loss.axis+=missedAxes(w,{level:h.c.level,tolerance:h.r.axisTolerance})/Math.max(metrics.windows,1);
 }
 const score=sum(Object.keys(loss),k=>loss[k]*weights[k]);
 return {score,loss};
}
// Vary width within the actual bands. Clipping is monotonic for a fixed number of windows.
function targetWidths(ctx,variant,scales){
 const {h}=ctx;
 if(h.c.target===null)return scales;
 const wanted=h.c.target*sum(h.walls,w=>wallArea(w,h.c));
 let lo=0,hi=ctx.layout.maxStretch;
 for(let i=0;i<32;i++){
  const factor=(lo+hi)/2;
  const made=sum(h.walls,w=>sum(proposal(ctx,w,variant,scales[w.index]*factor),o=>o.kind==='window'?area(o):0));
  if(made<wanted)lo=factor;else hi=factor;
 }
 return scales.map(v=>v*hi);
}
// Only move windows in the winning layout. Counts, dimensions and room assignments stay fixed.
function chooseAxes(ctx,base,candidates,validate){
 const {h,layout}=ctx;
 const bands=(w,i)=>segments(ctx,w,i).bands;
 const moves=layout.axisShifts.map(shift=>({shift,name:'сдвиг '+shift}));
 if(layout.snapAxes)moves.push({name:'привязка →',reverse:false},{name:'привязка ←',reverse:true});
 candidates.find(c=>c.name===base.name).axisBase=true;
 let best=base;
 for(const move of moves){
  const name=base.name+' · '+move.name;
  try{
   h.walls.forEach((w,i)=>{w.openings=structuredClone(base.rows[i])});
   snapAxes(ctx,move,bands);
   for(const w of h.walls)validate(h,w);
   const m=measureHouse(h),r=sightlines(h,ctx.sight);
   const entry={name,axisMove:true,through:r.clear,axisRank:r.goal==='clear'?-r.clear:r.clear,
    windows:m.windows,ratio:m.windowRatio,outside:base.outside,...evaluate(ctx,m)};
   candidates.push(entry);
   if(entry.axisRank<best.axisRank||entry.axisRank===best.axisRank&&entry.score<best.score)
    best={...entry,rows:h.walls.map(w=>w.openings)};
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   candidates.push({name,axisMove:true,rejection:e.message});
  }
 }
 return best;
}
function search(ctx,validate,scales){
 const {h,layout}=ctx,candidates=[];
 let best=null;
 const adapt=h.c.rooms.some(z=>z.glassTarget!==undefined);
 requireRule(!adapt||Number.isFinite(layout.roomTolerance)&&layout.roomTolerance>=0&&layout.roomTolerance<=1,'Неверный допуск комнаты');
 const aim=h.c.sightlines?.goal;
 if(aim==='clear'||aim==='avoid')requireRule(Array.isArray(layout.axisShifts)&&layout.axisShifts.length<=12&&
  layout.axisShifts.every(v=>Number.isFinite(v)&&Math.abs(v)<=1),'Оси · сдвиги от −1 до 1');
 const variants=adapt?layout.candidates.flatMap(v=>[v,{...v,name:v.name+' · комнаты',fitted:true}]):layout.candidates;
 for(const v of variants){
  try{
   const fitted=targetWidths(ctx,v,scales);
   for(const w of h.walls){
    w.openings=proposal(ctx,w,v,fitted[w.index]);
   }
   if(v.fitted)fitRooms(ctx,o=>glassArea(o,h.detail));
   for(const w of h.walls)validate(h,w);
   const m=measureHouse(h);
   requireRule(m.windows>0,'Дом без окон');
   if(h.c.target!==null)requireRule(Math.abs(h.c.target-m.windowRatio)<=layout.targetTolerance,'Цель вне допуска для этой раскладки');
   const entry={name:v.name,outside:0,windows:m.windows,ratio:m.windowRatio,...evaluate(ctx,m)};
   if(h.c.sightlines!==null){
    const r=sightlines(h,ctx.sight);
    entry.through=r.clear;
    entry.axisRank=r.goal==='clear'?-r.clear:r.goal==='avoid'?r.clear:0;
   }
   if(adapt){
    const outside=Math.max(0,...m.rooms.map(r=>(r.error??0)-layout.roomTolerance));
    Object.assign(entry,{fitted:!!v.fitted,roomRatios:m.rooms.map(r=>r.glassToFloor),outside});
   }
   const rows=h.walls.map(w=>w.openings);
   candidates.push(entry);
   if(!best||entry.outside<best.outside||entry.outside===best.outside&&entry.score<best.score)best={...entry,rows};
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   candidates.push({name:v.name,rejection:e.message});
  }
 }
 requireRule(best,'Нет раскладки. '+candidates[0]?.rejection);
 if(aim==='clear'||aim==='avoid')best=chooseAxes(ctx,best,candidates,validate);
 h.walls.forEach((w,i)=>{w.openings=best.rows[i]});
 h.choice={mode:'search',selected:best.name,candidates};
}
export function compose(h,lib,callbacks){
 const {rng,validate,legacy}=callbacks;
 const ctx=brief(h,lib,rng);
 if(h.c.sightlines!==null)ctx.sight=sightPlan(h);
 if(h.c.fixed!==null||h.c.composition==='legacy'){
  for(const w of h.walls){
   w.openings=h.c.fixed===null?legacy(h,w):structuredClone(h.c.fixed[w.index]);
   validate(h,w);
   if(h.c.fixed!==null)fixedBrief(ctx,w);
  }
  h.choice={mode:h.c.fixed===null?'legacy':'fixed',candidates:[]};
 }else{
  const scales=h.walls.map(()=>1+(rng()*2-1)*lib.layout.jitter);
  for(const [index,openings] of ctx.kept){
   const w=h.walls[index];
   w.openings=structuredClone(openings);validate(h,w);fixedBrief(ctx,w);
  }
  search(ctx,validate,scales);
 }
 const grid=h.c.spacing==null?null:spacing(ctx,segments,validate,()=>{
  const metrics=measureHouse(h);
  if(ctx.sight)sightlines(h,ctx.sight);
  return evaluate(ctx,metrics);
 });
 h.metrics=measureHouse(h);
 if(grid)h.metrics.spacing=grid;
 if(h.c.plot!==null)h.metrics.plot=plotReport(h);
 if(h.c.sightlines!==null)h.metrics.sightlines=sightlines(h,ctx.sight);
 roomLoss(ctx,h.metrics);
 if(h.c.target!==null)requireRule(Math.abs(h.metrics.windowRatio-h.c.target)<=ctx.layout.targetTolerance,'Цель несовместима с проёмами');
}

function checkCount(ctx,z,n){
 const limit=ctx.layout.uses[z.use].limit??Infinity;
 requireRule(n<=limit&&(z.optional||limit===0||n>0),'Число окон не согласовано с зоной комнаты');
}
function fixedBrief(ctx,w){
 const win=w.openings.filter(o=>o.kind==='window');
 requireRule(ctx.h.brief.roles[w.index]!=='blank'||win.length===0,'На стене без окон заданы окна');
 for(let i=0;i<ctx.h.c.floors;i++){
  const items=win.filter(o=>Math.floor(o.b/ctx.h.c.level)===i);
  for(const z of ctx.zones.get(w.index+'/'+(i+1))??[]){
   const touching=items.filter(o=>rgt(o)>z.from&&lft(o)<z.to);
   requireRule(touching.every(o=>lft(o)>=z.from&&rgt(o)<=z.to),'Окно пересекает границу комнаты');
   checkCount(ctx,z,touching.length);
  }
 }
}

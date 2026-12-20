import {lowerMissing} from './wings.mjs';
// Planar, mutually disjoint opening rectangles in a wall's own coordinates (metres).
const sorted=row=>row.slice().sort((a,b)=>a.u-b.u||a.b-b.b||a.width-b.width);
const height=o=>o.t-o.b;
const area=o=>height(o)*o.width;
const windows=row=>row.filter(o=>o.kind==='window');
const sum=(list,fn)=>list.reduce((v,o)=>v+fn(o),0);
const span=values=>Math.max(...values)-Math.min(...values);
const near=(x,y)=>Math.abs(x-y)<1e-8;
const overlap=(a,b,c,d)=>Math.max(0,Math.min(b,d)-Math.max(a,c));
function mirrored(a,b,axis){
 const u=2*axis-b.u;
 const dx=overlap(a.u-a.width/2,a.u+a.width/2,u-b.width/2,u+b.width/2);
 return dx*overlap(a.b,a.t,b.b,b.t);
}
export function mirrorIoU(row,axis){
 if(axis===null||!row.length)return null;
 const mass=sum(row,area);
 const cross=Math.min(mass,sum(row,a=>sum(row,b=>mirrored(a,b,axis))));
 return cross/(2*mass-cross);
}
function centre(row){
 const total=sum(row,area);
 return total?{x:sum(row,o=>o.u*area(o))/total,y:sum(row,o=>(o.t+o.b)*area(o)/2)/total}:null;
}
export function alignRow(row,tolerance){
 if(row.length<2)return {kind:'few',varying:null};
 const spans={top:span(row.map(o=>o.t)),bottom:span(row.map(o=>o.b)),middle:span(row.map(o=>(o.t+o.b)/2))};
 const varying=span(row.map(height))>tolerance;
 const matches=Object.keys(spans).filter(k=>spans[k]<=tolerance);
 const kind=!matches.length?'other':(!varying||matches.length>1?'ambiguous':matches[0]);
 return {kind,spans,varying};
}
function axes(row,previous,tolerance){
 if(previous===null)return null;
 return row.map(o=>{
  const distance=previous.length?Math.min(...previous.map(p=>Math.abs(p.u-o.u))):null;
  return {u:o.u,distance,matched:distance!==null&&distance<=tolerance};
 });
}
function unpaired(items){
 return items?.length?items.filter(x=>!x.matched).length/items.length:null;
}
function edgeFormat(o,w){
 return {u:o.u,b:o.b,width:o.width,height:height(o),ratio:height(o)/o.width,divisions:o.panes,
  edge:Math.min(o.u,w.length-o.u)-o.width/2,relativeWidth:o.width/w.length};
}
function rowsByFloor(h,w,win){
 const {level}=h.c,floors=w.floors??h.c.floors;
 const rows=Array.from({length:floors},(_,i)=>win.filter(o=>Math.floor(o.b/level)===i));
 return rows.map((row,i)=>{
  const prior=i?rows[i-1]:null;
  const comparable=row.filter(o=>!lowerMissing(w,i,o.u));
  const up=axes(comparable,prior,h.r.axisTolerance);
  const lower=i?sorted(w.openings.filter(o=>Math.floor(o.b/level)===i-1)):null;
  const withDoors=axes(comparable,lower,h.r.axisTolerance);
  const down=prior?axes(prior,row,h.r.axisTolerance):null;
  return {floor:i+1,overWing:row.length-comparable.length,withDoors,unpairedWithDoors:unpaired(withDoors),axes:up,reverseAxes:down,unpaired:unpaired(up),reverseUnpaired:unpaired(down),
   alignment:alignRow(row,h.r.axisTolerance),formats:row.map(o=>edgeFormat(o,w))};
 });
}
// Only an interior peak on the actual edge qualifies. A shed's high end is not a gable.
function gableAxis(w){
 const max=Math.max(...w.top.map(p=>p[1]));
 const peaks=w.top.filter(p=>near(p[1],max));
 return peaks.length===1&&peaks[0][0]>1e-8&&peaks[0][0]<w.length-1e-8?peaks[0][0]:null;
}
function gableReport(h,w,win,entry){
 const u=gableAxis(w);
 if(u===null||(w.roof??h.c.roof)!=='gable')return null;
 const top=win.filter(o=>Math.floor(o.b/h.c.level)===(w.floors??h.c.floors)-1);
 const pairs=top.filter(o=>o.u<u&&top.some(p=>p.u>u&&near(o.width,p.width)&&near(o.b,p.b)&&near(o.t,p.t)&&Math.abs((o.u+p.u)/2-u)<=h.r.axisTolerance)).length;
 const onAxisDoor=w.openings.some(o=>o.kind!=='window'&&Math.floor(o.b/h.c.level)===(w.floors??h.c.floors)-1&&Math.abs(o.u-u)<=h.r.axisTolerance);
 return {u,pairs,mirror:mirrorIoU(top,u),onAxisDoor,windows:top.length,nearest:top.length?Math.min(...top.map(o=>Math.abs(o.u-u))):null,
  fromCentre:u-w.length/2,fromEntry:entry===null?null:u-entry};
}
function facadeReport(h,w){
 const row=sorted(w.openings),win=windows(row),axis=w.length/2;
 const entry=row.find(o=>o.kind==='entry')?.u??null;
 const max=Math.max(...win.map(area));
 const largest=win.filter(o=>near(area(o),max)).map(o=>edgeFormat(o,w));
 return {axis,entry,sameAxes:entry===null?null:near(entry,axis),single:win.length===1,
  mirror:mirrorIoU(row,axis),windowMirror:mirrorIoU(win,axis),
  entryMirror:mirrorIoU(row,entry),entryWindows:mirrorIoU(win,entry),
  centroid:centre(row),windowCentroid:centre(win),largest,levels:rowsByFloor(h,w,win),
  gable:gableReport(h,w,win,entry)};
}
function difference(list,values){
 let inside=0,outside=0,a=0,b=0;
 for(let i=0;i<list.length;i++)for(let j=0;j<i;j++){
  const diff=Math.abs(values[i]-values[j]);
  if(list[i]===list[j]){inside+=diff;a++}else{outside+=diff;b++}
 }
 if(!a||!b)return null;
 return {inside:inside/a,outside:outside/b,contrast:inside/a-outside/b};
}
function randomOrder(length,state){
 const indices=Array.from({length},(_,i)=>i);
 for(let i=length-1;i>0;i--){
  state.v=(Math.imul(state.v,1664525)+1013904223)>>>0;
  const j=Math.floor((state.v/2**32)*(i+1));
  [indices[i],indices[j]]=[indices[j],indices[i]];
 }
 return indices;
}
function compareSizes(labels,values,permutations){
 const observed=difference(labels,values);
 if(!observed)return null;
 const controls=permutations.map(order=>difference(labels,order.map(i=>values[i])).contrast);
 return {...observed,controlMean:sum(controls,x=>x)/controls.length,
  range:[Math.min(...controls),Math.max(...controls)],constant:span(values)<1e-8};
}
function nearestFormats(items,labels,orders){
 const shuffled=orders.map(order=>{
  const result=[];
  order.forEach((item,slot)=>{result[item]=labels[slot]});
  return result;
 });
 return items.map((o,i)=>{
  const distances=items.map((p,j)=>({j,d:Math.hypot(p.width-o.width,p.height-o.height)})).sort((a,b)=>a.d-b.d);
  const closest=walls=>distances.find(x=>walls[i]!==walls[x.j])?.d??null;
  const distance=closest(labels);
  const controls=distance===null?[]:shuffled.map(closest);
  return {wall:o.i,u:o.u,distance,controlMean:controls.length?sum(controls,x=>x)/controls.length:null};
 });
}
function floorReport(walls,index,rules){
 const items=walls.flatMap((w,i)=>(w.levels[index]?.formats??[]).map(o=>({...o,i})));
 const state={v:rules.permutationSeed};
 const orders=Array.from({length:rules.permutations},()=>randomOrder(items.length,state));
 const labels=items.map(o=>o.i);
 const dimensions=['width','height','ratio'];
 const result=Object.fromEntries(dimensions.map(k=>[k,compareSizes(labels,items.map(o=>o[k]),orders)]));
 const nearest=nearestFormats(items,labels,orders);
 return {floor:index+1,windows:items.length,nearest,...result};
}
export function describe(h){
 const walls=h.walls.map(w=>facadeReport(h,w));
 const levels=Array.from({length:h.c.floors},(_,i)=>floorReport(walls,i,h.r));
 return {walls,levels};
}
export function orderLoss(h){
 const w=h.walls[0],order=h.c.order;
 if(order==='observe')return 0;
 const row=sorted(w.openings),entry=row.find(o=>o.kind==='entry');
 if(order==='gable'){
  const peak=gableReport(h,w,windows(row),entry?.u??null);
  if(peak?.onAxisDoor||peak?.pairs)return 1-(peak.mirror??0);
  return peak?.nearest==null?1:peak.nearest/w.length;
 }
 return 1-(mirrorIoU(windows(row),order==='entry'?entry.u:w.length/2)??0);
}

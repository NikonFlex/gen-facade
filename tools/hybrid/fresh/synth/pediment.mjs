// Physical gable ends of a gable roof. Coordinates are metres along the wall
// from w.start to w.end; shares are signed values divided by the wall length.
const eps=1e-9;
const finite=Number.isFinite;
const share=(value,length)=>finite(value)&&finite(length)&&length>0?value/length:null;
const roofOf=(h,w)=>w.roof??h.c?.roof??null;

export function peakOf(w){
 const top=w?.top;
 if(!Array.isArray(top)||top.length<3||!(finite(w.length)&&w.length>0))return null;
 if(top.some(p=>!Array.isArray(p)||!finite(p[0])||!finite(p[1])))return null;
 const heights=top.map(p=>p[1]),max=Math.max(...heights);
 const tolerance=Math.max(1e-7,Math.abs(max)*1e-9);
 // An eave is flat and a shed's high end lies at a wall end. A physical gable
 // needs an interior apex strictly above both actual ends of the section.
 if(max-Math.max(heights[0],heights.at(-1))<=tolerance)return null;
 const peaks=top.filter(p=>Math.abs(p[1]-max)<=tolerance);
 const left=Math.min(...peaks.map(p=>p[0])),right=Math.max(...peaks.map(p=>p[0]));
 if(right-left>Math.max(1e-7,w.length*1e-9))return null;
 const u=(left+right)/2;
 return u>eps&&u<w.length-eps?u:null;
}

function measured(u,axis,length){
 const distance=u-axis;
 return {u,uShare:share(u,length),distance,distanceShare:share(distance,length)};
}

function openingRows(h,w,axis){
 const level=h.c?.level,list=[];
 for(const o of w.openings??[]){
  if(!o||!finite(o.u))continue;
  list.push({
   kind:o.kind,
   ...measured(o.u,axis,w.length),
   width:o.width,
   height:finite(o.t)&&finite(o.b)?o.t-o.b:null,
   floor:finite(level)&&level>0&&finite(o.b)?Math.floor(o.b/level)+1:null
  });
 }
 return list.sort((a,b)=>a.u-b.u);
}

// Decks (porch, terrace, balcony, veranda) are platforms, never projections.
function deckRows(h,w,axis){
 const list=[];
 for(const d of h.decks??[]){
  if(!d)continue;
  let u=null,attachment=null;
  if(d.wall===w.index&&finite(d.u)){u=d.u;attachment='wall';}
  else if(d.across===w.index&&finite(d.otherU)){u=d.otherU;attachment='across';}
  if(u===null)continue;
  list.push({
   source:'deck',
   id:d.id,
   kind:h.metrics?.decks?.[d.id]?.type??d.kind,
   attachment,
   floor:d.floor,
   ...measured(u,axis,w.length),
   span:d.span,
   depth:finite(d.projection)?d.projection:null
  });
 }
 return list.sort((a,b)=>a.u-b.u);
}

// A projection for question 63 is a wing attached to this wall. Its centre is
// the middle of the wing's joining segment w.join on this wall, not a deck.
function projectionRows(w,axis){
 const join=w.join;
 if(!join||!finite(join.from)||!finite(join.to))return [];
 const id=finite(join.id)?join.id:null;
 const u=(join.from+join.to)/2;
 return [{
  source:'wing',
  id,
  from:join.from,
  to:join.to,
  floors:finite(join.floors)?join.floors:null,
  ...measured(u,axis,w.length)
 }];
}

function gableRecord(h,w){
 if(roofOf(h,w)!=='gable')return null;
 const axis=peakOf(w);
 if(axis===null)return null;
 const length=w.length,centre=length/2,offset=axis-centre;
 const openings=openingRows(h,w,axis),decks=deckRows(h,w,axis),projections=projectionRows(w,axis);
 const tolerance=finite(h.r?.axisTolerance)?h.r.axisTolerance:1e-2;
 const alignedWith=[];
 if(openings.some(o=>o.kind!=='window'&&Math.abs(o.distance)<=tolerance))alignedWith.push('door');
 if(projections.some(p=>Math.abs(p.distance)<=tolerance))alignedWith.push('projection');
 if(Math.abs(offset)<=tolerance)alignedWith.push('centre');
 return {
  wall:w.index,
  block:w.block??null,
  length,
  axis,
  axisShare:share(axis,length),
  centre,
  offset,
  offsetShare:share(offset,length),
  openings,
  decks,
  projections,
  alignedWith
 };
}

export function pediment(h){
 if(!h||!Array.isArray(h.walls))return [];
 const out=[];
 for(const w of h.walls){
  if(!w||!Array.isArray(w.top))continue;
  const record=gableRecord(h,w);
  if(record)out.push(record);
 }
 return out;
}

export default pediment;

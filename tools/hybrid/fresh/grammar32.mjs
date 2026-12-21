// Fixed definitions in docs/hybrid/gf32/grammar-protocol.md.
import assert from 'node:assert/strict';
import {matchPositions} from './synth/spacing.mjs';

export const thresholds=[.25,.5,.75];
const eps=1e-9;
const sum=xs=>xs.reduce((a,b)=>a+b,0);
const ratio=(x,n)=>n?x/n:null;
const centre=(first,last)=>(first.left+last.right)/2;
function median(xs){
 const s=xs.toSorted((a,b)=>a-b);
 return s.length?(s[Math.floor(s.length/2)]+s[Math.floor((s.length-1)/2)])/2:null;
}

function box(o){
 const width=o.right-o.left,height=o.t-o.b;
 assert.ok([o.left,o.right,o.b,o.t].every(Number.isFinite)&&width>0&&height>0,'Invalid box');
 return {...o,width,axis:centre(o,o),aspect:width/height};
}

function contrastPairs(gaps){
 return gaps.flatMap((gap,i)=>{
  const outside=[gaps[i-1],gaps[i+1]].filter(Number.isFinite);
  return gap!==null&&outside.length&&outside.every(x=>gap<x&&gap<=.75*x+eps)?[i]:[];
 });
}

function joins(boxes,breaks){
 return boxes.slice(1).map((b,i)=>{
  const a=boxes[i],gap=b.left-a.right;
  if(breaks.includes(i+1)||Math.min(a.t,b.t)<=Math.max(a.b,b.b))return null;
  assert.ok(gap>=-eps,'Overlapping windows in one row');
  return Math.max(0,gap);
 });
}

export function groupRow(input,threshold,breaks=[]){
 assert.ok(Number.isFinite(threshold)&&threshold>=0);
 const boxes=input.map(box).sort((a,b)=>a.left-b.left);
 if(breaks.length){
  assert.ok(breaks.every(i=>Number.isInteger(i)&&i>=1&&i<boxes.length));
  assert.ok(input.every((o,i)=>o.left===boxes[i].left),'Breaks require left-to-right ordering');
 }
 const gaps=joins(boxes,breaks);
 const steps=gaps.map((g,i)=>g===null?null:boxes[i+1].axis-boxes[i].axis);
 const relative=gaps.map((g,i)=>g===null?null:g/Math.min(boxes[i].width,boxes[i+1].width));
 const groups=[];
 for(let i=0;i<boxes.length;i++){
  if(i===0||relative[i-1]===null||relative[i-1]>threshold+eps)groups.push({start:i});
  const group=groups.at(-1);
  group.size=i-group.start+1;
  group.axis=centre(boxes[group.start],boxes[i]);
 }
 const sizes=groups.map(g=>g.size),pairs=contrastPairs(gaps);
 const ids=boxes.map(b=>b.voidId);
 const voids=ids.includes(null)||ids.includes(undefined)?null:new Set(ids).size;
 return {boxes,gaps,steps,relative,groups,sizes,voids,pairs,contrast:2*pairs.length};
}

function rowOf(w,floor,level,threshold){
 const boxes=[],cuts=[];
 if(w.join&&floor<w.join.floors)cuts.push([w.join.from,w.join.to]);
 for(const [id,o] of w.openings.entries()){
  const start=Math.floor(o.b/level),left=o.u-o.width/2,right=o.u+o.width/2;
  if(o.kind==='window'&&start===floor)boxes.push({left,right,b:o.b,t:o.t,voidId:id});
  else if(o.b<(floor+1)*level&&o.t>floor*level)cuts.push([left,right]);
 }
 boxes.sort((a,b)=>a.left-b.left);
 const breaks=boxes.slice(1).flatMap((b,i)=>
  cuts.some(([l,r])=>r>boxes[i].right&&l<b.left)?[i+1]:[]);
 return {...groupRow(boxes,threshold,breaks),wall:w.index,floor};
}

function alignment(rows,field,tolerance){
 let total=0,hits=0;
 for(const row of rows){
  const upper=rows.find(r=>r.wall===row.wall&&r.floor===row.floor+1);
  if(!upper)continue;
  const [a,b]=[row,upper].map(r=>r[field].map(o=>o.axis));
  hits+=matchPositions(a,b,tolerance).matched;
  total+=a.length+b.length;
 }
 return ratio(2*hits,total);
}

function shares(rows){
 const sizes=rows.flatMap(r=>r.sizes);
 const count=sum(sizes);
 return {grouped:ratio(sum(sizes.filter(n=>n>1)),count),
  doubles:ratio(sum(sizes.filter(n=>n===2)),count),
  contrast:ratio(sum(rows.map(r=>r.contrast)),count)};
}

export function houseGrammar(h,threshold=.5,includeRows=false){
 const rows=h.walls.flatMap(w=>{
  const levels=w.floor?[w.floor-1]:Array.from({length:w.floors??h.c.floors},(_,i)=>i);
  return levels.map(f=>rowOf(w,f,h.c.level,threshold));
 });
 const entry=shares(rows.filter(r=>r.wall===0)),other=shares(rows.filter(r=>r.wall!==0));
 const boxes=rows.flatMap(r=>r.boxes);
 const measure=key=>median(rows.flatMap(r=>r[key]).filter(Number.isFinite));
 return {windows:boxes.length,...shares(rows),entryGrouped:entry.grouped,otherGrouped:other.grouped,
  entryContrast:entry.contrast,otherContrast:other.contrast,
  pier:measure('gaps'),step:measure('steps'),relative:measure('relative'),
  aspect:median(boxes.map(b=>b.aspect)),axis:alignment(rows,'boxes',h.r.axisTolerance),
  groupAxis:alignment(rows,'groups',h.r.axisTolerance),...(includeRows?{rows}:{})};
}

function annotated(row,threshold){
 const boxes=row.windows.map(([left,right,top,bottom])=>({left,right,b:-bottom,t:-top}));
 const result=groupRow(boxes,threshold,row.breaks_after);
 assert.deepEqual(result.gaps,row.gaps_px);
 const boundaries=sizes=>sizes.slice(0,-1).map((_,i)=>sum(sizes.slice(0,i+1)));
 assert.equal(sum(row.groups),boxes.length);
 const reference=boundaries(row.groups),found=boundaries(result.sizes);
 const decisions=result.gaps.flatMap((g,i)=>g===null?[]:
  [{expected:!reference.includes(i+1),linked:!found.includes(i+1)}]);
 return {project:row.project,side:row.side,floor:row.floor,sizes:result.sizes,reference:row.groups,
  voids:result.voids,relative:result.relative,decisions};
}

function offset(rows,item){
 const pair=rows.filter(r=>r.project===item.project&&r.side===item.side);
 const lower=pair.find(r=>r.floor===1),upper=pair.find(r=>r.floor===2);
 assert.equal(pair.length,2);
 assert.equal(lower.sheet,upper.sheet);
 assert.equal(lower.plane,upper.plane);
 assert.deepEqual(lower.span_px,upper.span_px);
 const [left,right]=lower.span_px;
 const mid=(row,ids)=>(row.windows[ids[0]-1][0]+row.windows[ids.at(-1)-1][1])/2;
 const value=(mid(upper,[item.upper])-mid(lower,item.lower))/(right-left);
 assert.ok(Math.abs(value-item.offset_fraction)<=.000005+eps);
 return value;
}

export function controls(data,threshold=.5){
 assert.equal(data.train,false);
 assert.equal(data.purpose,'technical_only');
 assert.equal(data.unit,'sheet_px');
 assert.equal(data.axis,'outside_left_to_right');
 return {rows:data.rows.map(r=>annotated(r,threshold)),offsets:data.axes.map(a=>offset(data.rows,a))};
}

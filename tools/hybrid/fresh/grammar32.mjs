import assert from 'node:assert/strict';
import {groupRow} from './windowRows32.mjs';
export {groupRow,houseGrammar,thresholds} from './windowRows32.mjs';

const eps=1e-9;
const sum=xs=>xs.reduce((a,b)=>a+b,0);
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

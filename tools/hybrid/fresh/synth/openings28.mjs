import {detail,frame} from './details.mjs';
import {lamp21} from './appearance21.mjs';
import {requireRule as check} from './rules.mjs';

// Split only the measured area. A transom at the storey boundary belongs
// to the actual grid, so clipping two freshly framed windows would lose glass.
export const sliceGlass=Symbol('sliceGlass');
export function floorSlice(h,o,floor){
 const b=Math.max(o.b,floor*h.c.level),t=Math.min(o.t,(floor+1)*h.c.level);
 const {cells}=detail(o,h.detail);
 const glass=cells.reduce((a,p)=>a+p.width*Math.max(0,Math.min(t,p.y+p.height)-Math.max(b,p.y)),0);
 return {...o,b,t,[sliceGlass]:glass};
}

const rect=({x,y,width,height})=>[[x,y],[x+width,y],[x+width,y+height],[x,y+height]];
function windowParts(h,w,o,i){
 const detail=h.metrics.details[w.index].items[i];
 const light=h.decor.effects.windows&&lamp21(h);
 const glass=light?.power?light.color:h.colors?.glass??h.r.glass;
 const trim=h.colors?.trim??h.c.colors.trim??'#45372f';
 const pieces=[...detail.parts,...detail.cells];
 const parts=pieces.map((p,j)=>{
  const pane=!p.layer;
  return {key:'gf28-window-'+w.index+'-'+i+'-'+j,wall:w.index,opening:i,
   kind:p.layer??'glass',points:rect(p),glass:pane,color:pane?glass:trim,
   material:pane?'glass':'wood',z:0,depth:p.depth??frame.edge/4};
 });
 const l=o.u-o.width/2,r=o.u+o.width/2;
 parts[0].cut=[[l,o.b],[r,o.b],[r,o.t],[l,o.t]];
 return parts;
}

export function cutWindows(h){
 for(const w of h.walls)for(const [i,o] of w.openings.entries()){
  if(!o.doubleHeight)continue;
  h.decor??={parts:[],effects:{},log:[],glassArea:0};
  const conflict=h.decor.parts.find(p=>p.wall===w.index&&p.opening===i);
  check(!conflict,'Второй свет пересекает деталь '+conflict?.key);
  h.decor.glassArea+=h.metrics.details[w.index].items[i].glass;
  h.decor.parts.push(...windowParts(h,w,o,i));
 }
}

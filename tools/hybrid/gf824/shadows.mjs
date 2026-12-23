import assert from 'node:assert/strict';
import {localPoint21} from '../fresh/synth/decor21.mjs';
import {roomLight} from '../gf820/light.mjs';

// GF8.20 already includes 39, 40, 45, 47 and 54. Add only the missing
// families of this experiment, using the same wall-local prism envelope.
export function extraBoxes(h){
 return h.decor.parts.filter(p=>[13,17,48].includes(p.id)).map(p=>{
  const w=h.walls[p.wall];
  const u=p.points.map(([x])=>x),v=p.points.map(([,y])=>y);
  const a=Math.min(...u),b=Math.max(...u),l=Math.min(...v),t=Math.max(...v);
  const size=[b-a,t-l,p.depth];
  const center=localPoint21(w,(a+b)/2,(l+t)/2,p.z+p.depth/2);
  assert(size.every(x=>Number.isFinite(x)&&x>0)&&center.every(Number.isFinite));
  return {center,size,angle:Math.atan2(w.end[1]-w.start[1],w.end[0]-w.start[0])};
 });
}

export function extendedLight(h,plan){
 return roomLight({...h,platforms:h.platforms.concat(extraBoxes(h))},plan);
}

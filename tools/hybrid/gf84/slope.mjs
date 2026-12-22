import {registerHooks} from 'node:module';
import assert from 'node:assert/strict';

export const directions={rear:'к саду',left:'влево',right:'вправо'};

export function patchSlope(src) {
 const allow="k==='upper'||k==='decor'||";
 const plane="if(c.roof==='shed')return [[0,r/d,h]];";
 assert.equal(src.split(allow).length,2);
 assert.equal(src.split(plane).length,2);
 return src.replace(allow,allow+"(k==='gf84Slope'&&input.roof==='shed'&&['rear','left','right'].includes(input[k]))||")
  .replace(plane,`if(c.roof==='shed'){
  if(c.gf84Slope==='rear')return [[0,-r/d,h+r]];
  if(c.gf84Slope==='left')return [[r/w,0,h]];
  if(c.gf84Slope==='right')return [[-r/w,0,h+r]];
  return [[0,r/d,h]];
 }`);
}

export function checkPlane(h,eaves) {
 const {roof,gf84Slope:side,rise}=h.c;
 if(h.planes.length!==1||roof!=='shed'||!Object.hasOwn(directions,side))return false;
 const [a,b,c]=h.planes[0];
 const orientation={left:a>0&&b===0,right:a<0&&b===0,rear:a===0&&b<0};
 const heights=h.pts.map(([x,y])=>a*x+b*y+c);
 return orientation[side]&&Math.abs(Math.min(...heights)-eaves)<1e-6&&
  Math.abs(Math.max(...heights)-eaves-rise)<1e-6;
}

export function installSlope() {
 const core=new URL('../fresh/synth/core.mjs',import.meta.url).href;
 const inspect=new URL('../gf82/inspect.mjs',import.meta.url).href;
 registerHooks({load(url,ctx,next) {
  const mod=next(url,ctx);
  if(url!==core&&url!==inspect)return mod;
  const src=Buffer.from(mod.source).toString();
  if(url===core)return {...mod,source:patchSlope(src)};
  return {...mod,source:src.replace("roof: new Set(['roof', 'order'","roof: new Set(['roof', 'order', 'gf84Slope'")};
 }});
}

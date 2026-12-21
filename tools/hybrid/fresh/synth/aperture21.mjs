// Rectangular cuts are supplied to facade triangulation as interior rings.
// Keep recesses behind the wall plane; a reveal drawn on top would add volume.
export const ids=[21,30,35,175];
const rect=(a,b,c,d)=>[[a,b],[c,b],[c,d],[a,d]];
const part=(points,z,depth,color)=>({points,z,depth,color});
const onWall=(h,w)=>h.decks.filter(d=>d.wall===w.index||d.across===w.index);
function free(h,w,l,r,b,t){
 if(l<.01||r>w.length-.01||b<0||t>h.c.level-.15)return false;
 if(onWall(h,w).some(d=>Math.abs(d.u-(l+r)/2)<(d.span+r-l)/2+.12))return false;
 return !h.metrics.details[w.index].items.some(({outer:o})=>
  o.u+o.width/2+.1>l&&o.u-o.width/2-.1<r&&o.b<t&&o.t>b);
}
function niche(h,w,s,color){
 const width=.74*s,y=.75,t=y+1.25*s,depth=Math.min(h.r.thickness*.7,.11*s);
 for(let i=0;i<20;i++){
  const u=w.length/2+Math.ceil(i/2)*(i%2?-.4:.4);
  const a=u-width/2,b=u+width/2;
  if(a<.45||b>w.length-.45||!free(h,w,a,b,y,t))continue;
  const edge=.035*s,face=rect(a,y,b,t);
  const back=part(face,-depth,.01,h.colors?.accent??'#806857');
  const sides=[rect(a,y,a+edge,t),rect(b-edge,y,b,t),rect(a+edge,y,b-edge,y+edge),rect(a+edge,t-edge,b-edge,t)];
  return [{...back,cut:face},...sides.map(p=>part(p,.01-depth,depth-.01,color))];
 }
 return [];
}
function frame(h,box,opts,count){
 const [a,b,c,d]=box,e=.065*opts.scale,poly=rect(a,b,c,d);
 const color=opts.color??h.colors?.trim??'#45372f';
 const pieces=[{...part(rect(a,b,c,b+e),0,.045,color),cut:poly},part(rect(a,d-e,c,d),0,.045,color)];
 for(const u of [a,c-e])pieces.push(part(rect(u,b+e,u+e,d-e),0,.045,color));
 const step=(c-a-e)/count;
 for(let i=0;i<count;i++){
  const l=a+e+step*i;
  const cell=rect(l,b+e,l+step-e,d-e);
  if(i)pieces.push(part(rect(l-e,b+e,l,d-e),0,.045,color));
  pieces.push({...part(cell,.01,.009,h.colors?.glass??h.r.glass),glass:true});
 }
 return pieces;
}
function panorama(h,w,opts){
 if(h.c.casing!=='plain'||h.c.operable||h.c.casingFit)return [];
 return w.openings.flatMap((o,i)=>{
  if(o.kind!=='window'||o.width<1.6*opts.scale||o.t>h.c.level)return [];
  if(onWall(h,w).some(d=>Math.abs(d.u-o.u)<(d.span+o.width)/2+.15))return [];
  const box=[o.u-o.width/2,0,o.u+o.width/2,o.t];
  return frame(h,box,opts,Math.max(o.panes,2)).map(p=>({...p,opening:i}));
 });
}
function corner(h,w,opts){
 if(w.index>1||opts.wall!==undefined||h.c.keep.some(k=>k.wall<=1))return [];
 const b=.58,t=Math.min(2.42,h.c.level-.2),width=1.05*opts.scale;
 const first=h.walls[0],side=h.walls[1],edge=.035;
 const runs=[[first.length-edge-width,first.length-edge],[edge,edge+width]];
 if(!runs.every(([l,r],i)=>free(h,h.walls[i],l,r,b,t)))return [];
 const [l,r]=runs[w.index];
 return frame(h,[l,b,r,t],opts,1);
}
export function build(h,w,id,opts){
 const c=h.c;
 if(id===175&&w.block&&opts.wall===w.index)return annex(h,w,opts);
 if(c.plan!=='bar'||c.points||c.bay||c.recess||h.blocks.length||h.screens.length)return [];
 if(id===21)return niche(h,w,opts.scale,opts.color??h.colors?.trim??'#dccfb9');
 if(c.fixed||c.keep.some(k=>k.wall===w.index))return [];
 if(id===175)return garage(h,w,opts);
 return id===30?panorama(h,w,opts):corner(h,w,opts);
}

// A single integrated bay behind the street wall. The threshold is level with
// the drive and lower than the house floor. It does not imply a habitable room.
function garage(h,w,opts){
 const a=h.metrics.approach,c=h.c;
 if(!a||w.index!==0||c.grade||c.rooms.length||c.plot||c.sightlines||c.neighbours.length)return [];
 const {gate,gateWidth,depth,obstacles}=a.site;
 const left=gate-gateWidth/2+.24,right=left+3.1*opts.scale;
 if(gateWidth<4||left<.3||right-left<2.8||right+.24>gate+gateWidth/2||depth<5||c.depth<6.2)return [];
 if(a.paving.flat().some(([x])=>x<right+.12)||obstacles.some(([x,,u])=>x<right&&u>left))return [];
 if(!free(h,w,left-.12,right+.12,0,2.4))return [];
 return garageParts(h,opts,[left,right],depth);
}
// A new front-facing bay on the right wing cannot silently displace a window.
function annex(h,w,opts){
 const {c}=h,block=h.blocks.find(b=>b.id===w.block);
 if(c.plan!=='bar'||c.points||c.grade||c.site||c.fixed||c.plot||c.sightlines||c.neighbours.length)return [];
 if(h.blocks.length!==1||block.wall!==1||w.index!==block.walls[0]||block.floors!==1)return [];
 if(w.openings.length||block.to-block.from<6.2||c.rooms.length||c.decks.length||c.screens.length)return [];
 const width=3.1*opts.scale,left=(w.length-width)/2;
 if(width<2.8||left<.3||!free(h,w,left,w.length-left,0,2.4))return [];
 return garageParts(h,opts,[left,w.length-left],block.from+2);
}
function garageParts(h,opts,[left,right],depth){
 const c=h.c,b=-c.base+.02,t=b+2.35,l=left+.1,r=right-.1;
 if(t+.18>c.level||b<=-c.base)return [];
 const ink=h.colors?.trim??'#43454a',slab=h.colors?.plinth??'#8c897e';
 const door=opts.color??h.colors?.door??'#866352';
 const frame=part(rect(l,b,r,t),0,.05,ink);
 const out=[{...frame,cut:frame.points,kind:'garage_door'},part(rect(left,b-.02,right,b),0,depth,slab)];
 for(let i=0;i<6;i++)out.push(part(rect(l+.05,b+.04+i*.38,r-.05,b+.405+i*.38),.05,.03,door));
 out.push(part(rect(left,b,right,t+.1),-5.8,.1,slab));
 for(const x of [left,r])out.push(part(rect(x,b,x+.1,t+.1),-5.7,5.7,slab));
 out.push(part(rect(l,t,r,t+.1),-5.7,5.7,slab),part(rect(left,b-.02,right,b),-5.7,5.7,slab));
 return out;
}

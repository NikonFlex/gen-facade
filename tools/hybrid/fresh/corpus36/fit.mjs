// Fixed points of genfacade.snap in integer grid units, 20 per metre.
const mean=a=>Math.round(a.reduce((s,n)=>s+n,0)/a.length);
function median(values){
 const a=values.sort((x,y)=>x-y),i=Math.floor(a.length/2);
 return a.length%2?a[i]:(a[i-1]+a[i])/2;
}
function cluster(row,caps){
 const width=Math.max(12,Math.min(mean(row.map(o=>20*o.width)),...row.map(o=>caps.get(o))));
 const height=Math.max(18,mean(row.map(o=>20*(o.t-o.b))));
 const loss=row.reduce((s,o)=>s+(20*o.width-width)**2+(20*(o.t-o.b)-height)**2,0);
 return {width,height,loss,row};
}
function limit(o,w,level,reserve){
 const others=w.openings.filter(p=>p!==o&&Math.floor(p.b/level)===Math.floor(o.b/level));
 const room=Math.min(...others.map(p=>Math.abs(p.u-o.u)-.43));
 const edge=2*Math.min(o.u-.5,w.length-o.u-.5);
 const limit=reserve<0?Math.min(o.width+.3,Math.max(o.width,room),edge):o.width-reserve;
 return Math.floor(20*limit+1e-8);
}

export function sizes(h,reserve){
 const caps=new Map(h.walls.flatMap(w=>w.openings.filter(o=>o.kind==='window')
  .map(o=>[o,limit(o,w,h.c.level,reserve)])));
 const windows=[...caps.keys()];
 let best=Infinity,groups;
 for(const k of [0,1,-1,2,-2,10]){
  const score=o=>o.width+k*(o.t-o.b);
  const row=windows.slice().sort((a,b)=>score(a)-score(b));
  for(let i=1;i<=row.length;i++)for(let j=i;j<=row.length;j++){
   const parts=[row.slice(0,i),row.slice(i,j),row.slice(j)].filter(a=>a.length).map(r=>cluster(r,caps));
   const loss=parts.reduce((s,g)=>s+g.loss,0);
   if(loss<best){best=loss;groups=parts;}
  }
 }
 return new Map(groups.flatMap(g=>g.row.map(o=>[o,g])));
}

function align(row){
 // One common head for equal heights; different heights must survive the median snap.
 const y=median(row.map(o=>o.bottom)),h=median(row.map(o=>o.height));
 for(const o of row){
  if(Math.abs(o.bottom-y)>3||Math.abs(o.height-h)>3)continue;
  if(o.height===h&&Number.isInteger(y))o.bottom=y;
  else o.bottom=o.height>h?Math.floor(y)-4:Math.ceil(y)+4;
 }
}

export function fit(w,map,level,reserve){
 const row=w.openings.map(o=>{
  const {width,height}=map.get(o)??{width:o.kind==='entry'?18:24,height:Math.round((o.t-o.b)*20)};
  let x=Math.round(o.u*20-width/2);
  if(map.has(o)&&w.length)x=Math.max(10,Math.min(x,Math.floor(w.length*20+1e-8)-10-width));
  const top=map.has(o)&&reserve<0?Math.ceil(o.t*20-1e-8):Math.round(o.t*20);
  return {o,width,height,x,bottom:top-height};
 });
 const wins=row.filter(r=>map.has(r.o));
 for(const r of wins){
  const first=wins.find(a=>Math.abs(a.o.u-r.o.u)<=.15&&a.width===r.width);
  if(first)r.x=first.x;
 }
 for(const group of Map.groupBy(wins,r=>Math.floor(r.o.b/level)).values())align(group);
 return row.map(({o,width,height,x,bottom})=>({...o,width:width/20,u:(x+width/2)/20,
  b:bottom/20,t:(bottom+height)/20}));
}

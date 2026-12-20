import {requireRule} from './rules.mjs';
const eps=1e-8,check=(ok,message)=>requireRule(ok,'Подход · '+message);
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
const overlap=(a,b)=>a[2]>b[0]+eps&&b[2]>a[0]+eps&&a[3]>b[1]+eps&&b[3]>a[1]+eps;
const pad=([x,z,u,v],r)=>[x-r,z-r,u+r,v+r];
const inside=([x,z],[a,b,c,d])=>x>a+eps&&x<c-eps&&z>b+eps&&z<d-eps;
const angle=([x,z],[u,v])=>Math.atan2(Math.abs(x-u),z-v)*180/Math.PI;
const length=path=>path.slice(1).reduce((sum,p,i)=>sum+dist(p,path[i]),0);
export function stairSpec(h){
 const {c,r}=h,depth=h.terrace?c.projection:1,risers=Math.ceil(c.base/r.step);
 return {x:c.width*c.entryAt,depth,risers,rise:c.base/risers,tread:r.tread,
  width:Math.min(h.landing,2),foot:depth+(risers-1)*r.tread};
}
// Slab intersection with the open interior of a rectangle or box. Tangency is allowed.
function cuts(a,b,min,max){
 let start=0,end=1;
 for(let i=0;i<a.length;i++){
  const d=b[i]-a[i];
  if(Math.abs(d)<eps){
   if(a[i]<=min[i]+eps||a[i]>=max[i]-eps)return false;
  }else{
   const u=(min[i]-a[i])/d,v=(max[i]-a[i])/d;
   start=Math.max(start,Math.min(u,v));end=Math.min(end,Math.max(u,v));
   if(start>=end-1e-12)return false;
  }
 }
 return true;
}
const free=(a,b,blocks)=>!blocks.some(p=>cuts(a,b,p,p.slice(2)));
function bounding(box){
 const [x,,z]=box.center,[w,,d]=box.size,t=box.angle??0;
 const c=Math.abs(Math.cos(t)),s=Math.abs(Math.sin(t)),a=(c*w+s*d)/2,b=(c*d+s*w)/2;
 return [x-a,z-b,x+a,z+b];
}
function validate(h,site,st){
 const {gate,depth,width,gateWidth,mode='short',obstacles=[],eye=1.6}=site;
 const keys=['gate','depth','width','gateWidth','mode','obstacles','eye'];
 check(Object.keys(site).every(k=>keys.includes(k))&&['short','square'].includes(mode),'проверьте параметры участка');
 check([gate,depth,width,gateWidth,eye].every(Number.isFinite)&&eye>=.5&&eye<=2.5,'проверьте размеры и высоту взгляда');
 check(width>=.4&&width<=st.width&&gateWidth>=width&&gateWidth<=6,'ширина дорожки, калитки или лестницы');
 check(gate>=gateWidth/2+.1&&gate<=h.c.width-gateWidth/2-.1,'калитка за границей участка');
 check(depth>st.foot+width+eps&&depth<=20,'мало места у лестницы или глубина более 20 м');
 check(Array.isArray(obstacles)&&obstacles.length<=16,'до 16 препятствий');
 const solids=h.platforms.map(b=>[...bounding(b),b.center[1]-b.size[1]/2+h.c.base]).filter(p=>p[3]>eps);
 const extra=h.decks.filter(d=>!d.original&&d.floor===1).map(d=>{
  const xs=d.pts.map(p=>p[0]),zs=d.pts.map(p=>-p[1]);
  return pad([Math.min(...xs),Math.min(...zs),Math.max(...xs),Math.max(...zs)],.05);
 }).filter(p=>p[3]>eps&&p[2]>0&&p[0]<h.c.width);
 check(extra.length<=12,'более 12 вылетов перед домом');
 const stairs=[st.x-st.width/2,st.depth,st.x+st.width/2,st.foot];
 check(!extra.some(p=>overlap(p,stairs)),'площадка над лестницей');
 check(!solids.some(p=>p[3]>depth-eps&&p[0]<h.c.width&&p[2]>0),'площадка выходит на улицу');
 for(const [i,p] of obstacles.entries()){
  check(Array.isArray(p)&&p.length===5&&p.every(Number.isFinite),'нужны x1, вылет 1, x2, вылет 2 и высота');
  const [a,b,c,d,height]=p;
  check(a>=0&&c<=h.c.width&&a<c&&b>=h.r.clearance&&b<d&&d<=depth-.1&&height>0&&height<=5,'границы препятствия '+(i+1));
  check(!solids.some(q=>height>q[4]+eps&&overlap(p,q))&&!obstacles.slice(0,i).some(q=>overlap(p,q)),'пересечение препятствия '+(i+1));
 }
 return {gate,depth,width,gateWidth,mode,eye,obstacles,extra};
}
function simplify(path){
 const result=[];
 for(const point of path){
  if(result.length&&dist(result.at(-1),point)<eps)continue;
  const [a,b]=result.slice(-2);
  if(b&&Math.abs(dist(a,b)+dist(b,point)-dist(a,point))<1e-11)result.pop();
  result.push(point);
 }
 return result;
}
function graph(crossings,finish,blocks,area,square){
 const nodes=[finish],xs=new Set([finish[0]]),ys=new Set([area[3],finish[1]]),seen=new Set([finish.join()]);
 const edges=[[]];
 const valid=([x,y])=>x>=area[0]&&y>=area[1]&&x<=area[2]&&y<=area[3]&&!blocks.some(p=>inside([x,y],p));
 if(!valid(finish))return null;
 function add(p){
  if(valid(p)&&!seen.has(p.join())){nodes.push(p);edges.push([]);seen.add(p.join())}
 }
 for(const x of crossings){xs.add(x);add([x,area[3]])}
 const startCount=nodes.length-1;
 if(!startCount)return null;
 for(const [a,b,c,d] of blocks)for(const x of [a,c])for(const y of [b,d]){
  if(square){xs.add(x);ys.add(y)}else add([x,y]);
 }
 if(square)for(const x of xs)for(const y of ys)add([x,y]);
 function link(i,j){
  const a=nodes[i],b=nodes[j];
  if(!free(a,b,blocks))return;
  const cost=dist(a,b);
  edges[i].push([j,cost]);edges[j].push([i,cost]);
 }
 if(square)for(const k of [0,1]){
  const ids=nodes.map((_,i)=>i).sort((a,b)=>nodes[a][k]-nodes[b][k]||nodes[a][1-k]-nodes[b][1-k]);
  ids.slice(1).forEach((j,i)=>{if(nodes[ids[i]][k]===nodes[j][k])link(ids[i],j)});
 }else nodes.forEach((_,i)=>{for(let j=0;j<i;j++)link(i,j)});
 return shortest(nodes,edges,startCount);
}
function shortest(nodes,edges,startCount){
 const cost=nodes.map(()=>Infinity),prev=[],seen=new Set();
 cost[0]=0;
 for(;;){
  let i=-1;
  for(let j=0;j<nodes.length;j++)if(!seen.has(j)&&cost[j]<(cost[i]??Infinity))i=j;
  if(i<0)break;
  seen.add(i);
  for(const [j,d] of edges[i])if(cost[i]+d<cost[j]-eps){cost[j]=cost[i]+d;prev[j]=i}
 }
 let start=1;
 for(let j=2;j<=startCount;j++)if(cost[j]<cost[start]-eps)start=j;
 if(!Number.isFinite(cost[start]))return null;
 const path=[];
 for(let i=start;i!==undefined;i=prev[i])path.push(nodes[i]);
 return simplify(path);
}
function rayBox(from,to,box){
 const [x,y,z]=box.center,[w,b,d]=box.size,t=box.angle??0,c=Math.cos(t),s=Math.sin(t);
 const local=([a,u,v])=>[(a-x)*c-(v-z)*s,u-y,(a-x)*s+(v-z)*c];
 return cuts(local(from),local(to),[-w/2,-b/2,-d/2],[w/2,b/2,d/2]);
}
function visibility(h,site,o){
 const eye=[site.gate,site.eye-h.c.base,site.depth];
 const boxes=h.platforms.filter(p=>bounding(p)[3]>eps);
 let seen=0;
 for(let i=0;i<12;i++)for(let j=0;j<24;j++){
  const p=[o.u+o.width*((i+.5)/12-.5),o.b+(o.t-o.b)*(j+.5)/24,0];
  if(site.obstacles.some(([x,z,u,v,height])=>cuts(eye,p,[x,-h.c.base,z],[u,height-h.c.base,v])))continue;
  if(!boxes.some(box=>rayBox(eye,p,box)))seen++;
 }
 return seen/288;
}
function yardRoute(site,st,blocks,area,square){
 const {width,gate,gateWidth,depth}=site,r=width/2;
 const gap=(gateWidth-width)/2,finish=[st.x,st.foot+r];
 const xs=new Set([gate,gate-gap,gate+gap]);
 for(const b of blocks)for(const x of [b[0],b[2]])if(Math.abs(x-gate)<=gap)xs.add(x);
 if(Math.abs(st.x-gate)<=gap)xs.add(st.x);
 const choices=[...xs].sort((a,b)=>Math.abs(a-gate)-Math.abs(b-gate));
 const path=graph(choices,finish,blocks,area,square);
 if(!path)return null;
 const yard=simplify([[path[0][0],depth],...path,[st.x,st.foot]]);
 return {yard,stairAngle:angle(path.at(-2),finish)};
}
function routeData(mode,{yard,stairAngle},st,o,base){
 const path=simplify([...yard,[st.x,st.depth],[o.u,0]]);
 const turns=path.slice(1,-1).map(([x,y],i)=>{
  const [a,b]=path[i],[u,v]=path[i+2];
  return Math.atan2(Math.abs((x-a)*(v-y)-(y-b)*(u-x)),(x-a)*(u-x)+(y-b)*(v-y))*180/Math.PI;
 });
 const direct=dist(path[0],[o.u,0]),total=length(path);
 const levels=yard.map(([x,v])=>[x,v,-base]);
 for(let i=1;i<=st.risers;i++){
  const y=i===st.risers?0:i*st.rise-base,v=st.foot-(i-1)*st.tread;
  levels.push([st.x,v,y]);
  if(i<st.risers)levels.push([st.x,v-st.tread,y]);
 }
 levels.push([o.u,0,0]);
 return {mode,yard,path,levels,crossing:yard[0][0],length:total,direct,ratio:total/direct,turns,
  stairAngle,doorAngle:angle([st.x,st.depth],[o.u,0])};
}
export function approach(h){
 const st=stairSpec(h),site=validate(h,h.c.site,st),{depth,width,gate,mode,extra,obstacles}=site;
 const door=h.walls[0].openings.find(o=>o.kind==='entry'),r=width/2;
 const area=[r,st.foot+r,h.c.width-r,depth-r];
 const blocks=[...extra,...obstacles].map(b=>pad(b,r)).filter(p=>overlap(p,area));
 const candidates=['short','square'].map(k=>{
  const path=yardRoute(site,st,blocks,area,k==='square');
  return path?routeData(k,path,st,door,h.c.base):{mode:k,reason:'Нет прохода заданной ширины'};
 });
 const selected=candidates.find(v=>v.mode===mode);
 check(!selected.reason,selected.reason);
 return {...selected,paving:paving(selected.yard,site,st),site,stairs:st,candidates,gateVisible:visibility(h,site,door),
  visible:visibility(h,{...site,gate:selected.crossing},door),
  gateDirect:Math.hypot(gate-door.u,depth),gateOffset:gate-door.u,offset:selected.crossing-door.u,
  entry:door.u,doorWidth:door.width,threshold:door.b,wallOffset:door.u-h.c.width/2};
}
// Sweep the same axis-aligned square that was used in the visibility graph.
function paving(yard,site,st){
 const r=site.width/2;
 function corners([x,y]){
  return [x-r,x+r].flatMap(a=>[Math.max(st.foot,y-r),Math.min(site.depth,y+r)].map(b=>[a,b]));
 }
 function chain(points){
  const out=[];
  for(const p of points){
   while(out.length>=2){
    const [x,y]=out.at(-2),[u,v]=out.at(-1);
    if((u-x)*(p[1]-y)-(v-y)*(p[0]-x)>1e-12)break;
    out.pop();
   }
   out.push(p);
  }
  return out.slice(0,-1);
 }
 return yard.slice(1).map((p,i)=>{
  const pts=[...corners(yard[i]),...corners(p)].sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  return chain(pts).concat(chain(pts.reverse()));
 });
}
export function approachImage(h){
 const {site,stairs:st,entry,doorWidth,path,paving,crossing}=h.metrics.approach;
 const {gate,gateWidth,depth,obstacles,extra}=site;
 const box=(x,y,w,d,color)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+d+'" fill="'+color+'"/>';
 const polygon=(p,i)=>'<polygon data-paving="'+i+'" points="'+p.join(' ')+'" fill="#fff5dc"/>';
 const rect=([x,y,u,v],c)=>box(x,y,u-x,v-y,c);
 const pavingSvg=paving.map(polygon).join('');
 const steps=Array.from({length:st.risers-1},(_,i)=>box(st.x-st.width/2,st.depth+i*st.tread,st.width,st.tread-.02,'#aebbbb')).join('');
 const plots=obstacles.map(p=>rect(p,'#356555')).join('');
 const edges=extra.map(([a,b,c,d])=>rect([Math.max(0,a),0,Math.min(h.c.width,c),d],'#a0a9ae')).join('');
 const front=box(0,-.17,h.c.width,.17,'#193d4a')+box(entry-doorWidth/2,-.18,doorWidth,.22,'#cd6938');
 const gateLine=box(0,depth,gate-gateWidth/2,.12,'#193d4a')+box(gate+gateWidth/2,depth,h.c.width-gate-gateWidth/2,.12,'#193d4a');
 const landing=box(st.x-h.landing/2,0,h.landing,st.depth,'#c7cecb');
 const line='<polyline id="route" points="'+path.join(' ')+'" fill="none" stroke="#b85127" stroke-width=".08"/>';
 const sight='<path d="M'+crossing+' '+depth+'L'+entry+' 0" stroke="#30576a" stroke-dasharray=".1 .12" stroke-width=".04"/>';
 return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-.15 -.25 '+(h.c.width+.3)+' '+(depth+.5)+'">'+
  box(0,0,h.c.width,depth,'#dbe6d6')+pavingSvg+plots+edges+landing+steps+front+gateLine+sight+line+'</svg>';
}

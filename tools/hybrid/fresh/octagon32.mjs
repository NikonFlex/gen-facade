// Real octagons. Each edge [i,j,s,a,b] bounds x[i]+s*x[j] in [a,b].
function feasible({x,lo,hi,edges},radius){
 const arcs=[],p=x.flatMap(v=>[v,-v]);
 function upper(i,j,c){
  arcs.push([j^1,i,c],[i^1,j,c]);
 }
 for(const [i,j,s,a,b] of edges){
  const u=2*i,v=2*j+(s===-1?1:0);
  if(b!=null)upper(u,v,b);
  if(a!=null)upper(u^1,v^1,-a);
 }
 for(let i=0;i<x.length;i++){
  const a=Math.max(lo[i],x[i]-radius),b=Math.min(hi[i],x[i]+radius);
  if(a>b+1e-10)return null;
  arcs.push([2*i,2*i+1,-2*a],[2*i+1,2*i,2*b]);
 }
 for(let step=0;step<p.length;step++){
  let changed=false;
  for(const [u,v,w] of arcs){
   if(p[u]+w<p[v]-1e-11){
    p[v]=p[u]+w;
    changed=true;
   }
  }
  if(!changed)return x.map((_,i)=>(p[2*i]-p[2*i+1])/2);
 }
 return null;
}

export function minimax(problem){
 const {x,lo,hi}=problem;
 let left=0,right=Math.max(...x.map((v,i)=>Math.max(v-lo[i],hi[i]-v)));
 let values=feasible(problem,right);
 if(!values)return null;
 while(right-left>1e-8){
  const mid=(left+right)/2,trial=feasible(problem,mid);
  if(trial){right=mid;values=trial}
  else left=mid;
 }
 return {values,shift:Math.max(...x.map((v,i)=>Math.abs(values[i]-v)))};
}

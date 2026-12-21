import {Constraint,requireRule} from './rules.mjs';
const eps=1e-10;
const windows=row=>row.filter(o=>o.kind==='window');
const area=items=>items.reduce((sum,o)=>sum+o.width*(o.t-o.b),0);
// Validated windows on a wall have disjoint interiors, so pairwise intersections add.
export function difference(left,right){
 let sum=0,both=0;
 for(const [i,w] of left.entries()){
  const a=windows(w),b=windows(right[i]);
  sum+=area(a)+area(b);
  for(const x of a)for(const y of b){
   const width=Math.min(x.u+x.width/2,y.u+y.width/2)-Math.max(x.u-x.width/2,y.u-y.width/2);
   both+=Math.max(0,width)*Math.max(0,Math.min(x.t,y.t)-Math.max(x.b,y.b));
  }
 }
 return sum?Math.max(0,(sum-2*both)/(sum-both)):0;
}

export function shortlist(lib,input,build,options={}){
 const {adaptArea=false,varyProfile=false,glass=null,tolerance=.02,minDifference=.15,seeds=3}=options;
 const fraction=x=>Number.isFinite(x)&&x>=0&&x<=1;
 requireRule(Object.keys(options).every(k=>['adaptArea','varyProfile','glass','tolerance','minDifference','seeds'].includes(k))
  &&typeof adaptArea==='boolean'&&typeof varyProfile==='boolean'&&(glass===null||fraction(glass))&&fraction(tolerance)&&fraction(minDifference)
  &&Number.isInteger(seeds)&&seeds>=1&&seeds<=10,'Отбор · проверьте настройки');
 const c={...lib.defaults,...input};
 requireRule(Number.isInteger(c.seed)&&c.seed>=0&&c.seed<=lib.limits.seed[1]&&Object.hasOwn(lib.profiles,c.profile),
  'Отбор · неверный seed или профиль');
 const profiles=[c.profile];
 if(varyProfile&&c.fixed===null)profiles.push(...Object.keys(lib.profiles).filter(p=>p!==c.profile));
 const pool=[],selected=[];
 for(let n=0;n<(c.fixed===null?seeds:1);n++)for(const profile of profiles){
  attempt((c.seed+n)%(lib.limits.seed[1]+1),profile,c.target);
 }
 if(adaptArea&&glass>0&&c.target===null&&c.fixed===null&&c.composition!=='legacy'){
  for(const p of pool.slice())if(p.glass>0){
   const target=+(glass*p.gross/p.glass).toFixed(10);
   if(target>0&&target<1)attempt(p.seed,p.profile,target);
  }
 }
 function attempt(seed,profile,target){
  const p={seed,profile,target};
  pool.push(p);
  try{
   const h=build(lib,{...input,seed,profile,target});
   p.gross=h.metrics.windowRatio;
   p.glass=h.metrics.glassRatio;
   p.loss=glass===null?0:Math.abs(p.glass-glass);
   p.count=h.metrics.windows;
   if(p.loss>tolerance+eps)p.rejection='Стекло вне допуска';
   else if(h.metrics.rooms.some(r=>r.error>lib.layout.roomTolerance+eps))p.rejection='Стекло комнаты вне допуска';
   else p.rows=h.walls.map(w=>w.openings);
  }catch(e){
   if(!(e instanceof Constraint))throw e;
   p.rejection=e.message;
  }
 }
 const remaining=pool.filter(p=>!p.rejection).sort((a,b)=>a.loss-b.loss);
 while(remaining.length&&selected.length<3){
  let best=null;
  for(const p of remaining){
   p.distance=selected.length?Math.min(...selected.map(s=>difference(p.rows,s.rows))):null;
   if(p.distance!==null&&(p.distance<=eps||p.distance+eps<minDifference))continue;
   if(!best||p.distance>best.distance+eps)best=p;
  }
  if(!best)break;
  best.rank=selected.push(best);
  remaining.splice(remaining.indexOf(best),1);
 }
 for(const p of remaining)p.reason=selected.length===3?'Вне тройки':'Слишком похож';
 return {pool,selected};
}

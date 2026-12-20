import {geometryOnly} from './core.mjs';
import assert from 'node:assert/strict';
import {matchPositions} from './spacing.mjs';
import lib from './library.json' with {type:'json'};
const fixed=h=>h.walls.map(w=>w.openings);
const clean=xs=>xs.map(({u,...o})=>o);
const round=x=>x==null?'-':x.toFixed(5);
function input(plan,seed,profile){
 const long=plan==='long',skew=plan==='skew',bay=plan==='bay',gap=plan==='storage',width=long||bay?24:16+(seed%3)*2;
 const wall=bay?4:skew?2:0,floor=2,L=width*(bay ? .22 : skew ? .75 : 1);
 const fraction=long ? .40+seed*.025 : bay ? .5 : gap ? .25 : [.25,.36,.45,.5][seed%4],seam=L*fraction;
 const rooms=lib.spacingExample.rooms.map((z,i)=>({...z,wall,floor,from:i?seam:0,to:i?L:seam}));
 if(gap){
  rooms[1].from=L-seam;
  rooms.push({wall,floor,from:seam,to:L-seam,use:'storage'});
 }
 const spacing={wall,floor,mode:'compare'};
 const c={plan:skew||gap||long?'bar':plan,seed,width,depth:12,deck:'none',composition:long?'open':'balanced',pitch:gap||long?1.9:2.4,profile,rooms,spacing};
 if(skew)c.points=[[0,0],[1,0],[.75,1],[0,1]];
 return {c,L,wall,seam};
}
console.log('plan seed profile wall length seam mode n locked trivial shift referenceMAE unpaired belowMAE unpairedBelow missingBelow localMAE localUnpaired reason'.split(' ').join('\t'));
for(const plan of [...Object.keys(lib.plans),'skew','storage','long'])for(const profile of ['tall','narrow','wide'])for(let seed=0;seed<8;seed++){
 const {c,L,wall,seam}=input(plan,seed,profile);
 const h=geometryOnly(lib,c),base=h.metrics.spacing;
 const n=base.original.axes.length;
 // Synthetic check marks independent of window positions, offset from exact half steps.
 const reference=Array.from({length:n},(_,i)=>(i+.45)*L/n);
 const local=c.rooms.flatMap(z=>{
  const count=base.original.axes.filter(u=>u>=z.from&&u<=z.to).length;
  return Array.from({length:count},(_,i)=>z.from+(i+.45)*(z.to-z.from)/count);
 });
 const b=geometryOnly(lib,{...c,spacing:{...c.spacing,reference}});
 assert.deepEqual(b.walls,h.walls);
 for(const mode of ['wall','rooms']){
  const r=b.metrics.spacing[mode];
  const localMatch=r.rejection?null:matchPositions(r.axes,local,h.r.axisTolerance);
  const selected={...c,spacing:{...c.spacing,mode,reference}};
  if(!r.rejection){
   const a=geometryOnly(lib,selected);
   assert.deepEqual(r.axes,base[mode].axes);
   const unaffected=w=>w.openings.filter(o=>o.kind!=='window'||o.b<h.c.level);
   assert.deepEqual(unaffected(a.walls[wall]),unaffected(h.walls[wall]));
   assert.deepEqual(a.walls[wall].openings.filter(o=>o.kind==='window'&&o.b>=h.c.level).map(o=>o.u).sort((x,y)=>x-y),r.axes);
   for(const w of h.walls)assert.deepEqual(w.index===wall?clean(a.walls[wall].openings):a.walls[w.index].openings,
    w.index===wall?clean(w.openings):w.openings);
   assert.ok(Math.abs(a.metrics.glassArea-h.metrics.glassArea)<1e-8);
   assert.deepEqual(geometryOnly(lib,{...selected,fixed:fixed(a),roles:a.brief.roles}).walls,a.walls);
  }else assert.throws(()=>geometryOnly(lib,selected),/Сетка/);
  console.log([plan,seed,profile,wall,round(L),round(seam),mode,n,
   r.grids?.filter(g=>g.locked).length??'-',r.grids?.filter(g=>g.trivial).length??'-',
   round(r.shift?.mae),round(r.reference?.mae),r.reference?.unpaired??'-',round(r.below?.mae),
   r.below?.unpaired??'-',r.below?.missing??'-',round(localMatch?.mae),localMatch?.unpaired??'-',r.phase??'ok'].join('\t'));
 }
}

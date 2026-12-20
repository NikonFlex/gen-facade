import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {generate} from './core.mjs';
import {shadeStudy} from './shade.mjs';
const offset=process.argv[3]==='centers'?()=>.5:undefined;
const lib=JSON.parse(readFileSync(process.argv[2]));
const {sunStudy:example,...bar}=lib.shadeExample;
const court={plan:'court',width:16,depth:10,deck:'none',grade:0,grid:'fan',
 decks:[{wall:4,floor:1,u:3.2,span:4.2,projection:2,cover:true}]};
const cases=[
 ['bar',bar,0,180,'cover'],
 ['court',court,1,0,'cover'],
 ['balcony',{...bar,canopy:false,deck:'both'},1,180,'balcony']
];
const fixed=h=>h.walls.map(w=>w.openings);
const format=v=>v===null?'-':v.toFixed(6);
function compare(h,settings){
 const sample=step=>shadeStudy({...h,c:{...h.c,sunStudy:{...settings,step}}},offset).hours;
 const coarse=sample(.15),fine=sample(.075);
 return fine.map((r,i)=>{
  const a=coarse[i],floor=settings.seat.deck,b=r.decks[floor];
  for(const p of [r.glass,r.exit,b,r.seat]){
   if(p.state==='sun')assert.ok(Math.abs(p.shade-p.without-p.delta)<1e-8);
   else assert.equal(p.delta,0);
  }
  return [r.hour,r.glass.state,...[r.altitude,r.glass.area,r.glass.shade,r.glass.without,r.glass.delta,
   r.exit.shade,b.shade,b.without,r.seat.shade,r.seat.without,a.glass.shade,a.glass.delta,a.decks[floor].shade].map(format)];
 });
}
console.log('case day reach hour state altitude area shade without delta exit floor floorWithout seat seatWithout coarse coarseDelta coarseFloor'.split(' ').join('\t'));
for(const [id,c,deck,front,part] of cases){
 const base=generate(lib,c),wall=base.decks[deck].wall;
 const seat={...example.seat,deck:part==='cover'?deck:0};
 for(const day of [80,172]){
  let previous;
  for(const coverRatio of part==='cover'?[.25,.5,1]:[1]){
   const h=generate(lib,{...c,coverRatio,fixed:fixed(base)});
   assert.deepEqual(fixed(base),fixed(h));
   const rows=compare(h,{...example,day,wall,front,deck,part,seat,hours:[0,8,10,12,14,16,20]});
   const reach=part==='cover'?h.metrics.decks[deck].coverDepth:h.decks[deck].projection;
   rows.forEach((row,i)=>{
    if(previous){
     assert.equal(previous[i][5],row[5]);
     assert.ok(+previous[i][6]<=+row[6]);
     assert.equal(previous[i][9],row[9]);
    }
    console.log([id,day,reach,...row].join('\t'));
   });
   previous=rows;
  }
 }
}

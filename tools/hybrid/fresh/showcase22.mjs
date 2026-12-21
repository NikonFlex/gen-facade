import {readFileSync,writeFileSync,mkdirSync,copyFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {generate,Constraint,elevation21} from './synth/core.mjs';
import {profiles21} from './synth/styles21.mjs';

// Art direction for the demonstration. These choices do not define historic styles.
const looks=[
 ['flat shed','3 4 5','plaster concrete slats'],
 ['flat','4 5 10','cassette metal concrete'],
 ['shed flat gable','3 8 15','slats plaster panel_grid'],
 ['gable','9 10 11','board_batten profiled_sheet wood'],
 ['gable shed','6 7 8','wood siding board_batten'],
 ['gable','7 6 7','siding board_batten wood'],
 ['gable shed','8 9 19','wood imitation_timber log'],
 ['gable','12 13 14','wood blockhouse imitation_timber'],
 ['gable','0 2 23','plaster plaster plaster'],
 ['gable','17 19 20','log blockhouse wood'],
 ['hip gable','0 1 2','plaster wood siding'],
 ['gable hip shed','15 16 34','clinker plaster brick'],
 ['hip gable','0 1 2','plaster ashlar plaster'],
 ['hip flat gable','1 0 2','ashlar plaster plaster'],
 ['gable hip','33 34 35','brick clinker brick'],
 ['hip gable','33 34 16','brick brick clinker'],
 ['gable','21 22 23','siding siding_narrow siding_wide'],
 ['gable','21 23 6','board_batten siding wood'],
 ['gable','24 25 26','siding wood siding_dutch'],
 ['hip gable','27 28 29','brick_long plaster clinker'],
 ['hip flat gable','30 31 32','plaster stone plaster'],
 ['gable hip','32 30 2','plaster stone plaster'],
 ['hip gable','30 2 31','plaster ashlar plaster'],
 ['gable hip','31 30 32','plaster plaster stone']
];
const exampleSupport={9:[1,2,3,4],10:[20],11:[89],13:[5,89],15:[114],16:[5],17:[114]};
const pick=(s,i)=>s.split(' ')[i%s.split(' ').length];
function proposal({id,items},i){
 const [roofs,themes,materials]=looks[id-1],k=i%5,j=Math.floor(i/5);
 const roof=pick(roofs,k+j),theme=+pick(themes,2*k+j),material=pick(materials,k+j);
 const floors=[1,2,2,1,3][k],depth=[10,8,11,7,9][k];
 const width=[9,12,16,15,11][k]+id/10;
 const plan=pick(roof==='hip'?'bar cut bay':'bar cut wing bay court',k+j);
 const deck=id===7?'terrace':id===12?(floors===1?'terrace':'both'):pick(floors===1?'terrace none':'both balcony terrace none',k+j);
 const profile=pick(id<=5||id===20?'wide band tall':'tall narrow tall wide',k+j);
 const rise=roof==='flat'?.4:Math.min(4,([4,8,9,19].includes(id)?.36:id===20?.12:.23)*width+[0,.5,-.4][j%3]);
 return {width,depth,plan,floors,roof,theme,material,profile,rise,deck,grade:0,seed:id*1000+i,
  canopy:deck==='terrace'&&id!==7&&(id===12||j%2===0),span:[4,5,6,7,4.5][k],projection:1.6+.3*(j%4),
  casing:pick(id<=5||id===17?'plain':'plain board crown',j),composition:pick('balanced open quiet',k+j),
  entryAt:pick('0.5 0.35 0.65 0.5',j)*1,pitch:2.4+.3*(j%4),decor:id===9?{items,color:'#45322a'}:{items}};
}
export function proposals(profile){
 return Array.from({length:60},(_,i)=>proposal(profile,i));
}
export const volume=c=>[c.width,c.depth,c.plan,c.floors,c.roof,c.rise].join('/');
const features=['plan','floors','roof','deck','profile'];
function rank(row,chosen){
 const distance=other=>features.filter(key=>row.input[key]!==other.input[key]).length;
 const spread=chosen.length?Math.min(...chosen.map(distance)):0;
 return [row.support?.length??0,row.applied.length,spread,row.front.length,row.windows??0];
}
function compare(a,b){
 return a.reduce((order,value,i)=>order||value-b[i],0);
}
export function choose(pool){
 const chosen=[];
 for(const depth of [8,10,11,7,9]){
  const candidates=pool.filter(x=>x.input.depth===depth&&x.applied.length);
  if(!candidates.length)throw Error('Нет непустого оформления для глубины '+depth);
  candidates.sort((a,b)=>compare(rank(b,chosen),rank(a,chosen)));
  chosen.push(candidates[0]);
 }
 return chosen;
}
function inspect(lib,input,id){
 const h=generate(lib,input),ok=h.decor.log.filter(r=>r.status==='applied');
 const applied=[...new Set(ok.map(r=>r.id))];
 const support=applied.filter(n=>exampleSupport[id]?.includes(n));
 const front=ok.filter(r=>r.wall===0).map(r=>r.id);
 const windows=h.walls.flatMap(w=>w.openings).filter(o=>o.kind==='window').length;
 return {input,applied,support,front,windows};
}
function collect(lib,profile){
 const pool=[],errors={};
 for(const input of proposals(profile)){
  try{pool.push(inspect(lib,input,profile.id))}
  catch(e){
   if(!(e instanceof Constraint))throw e;
   const reason=e.message;
   errors[reason]??=0;
   errors[reason]++;
  }
 }
 const rows=choose(pool).map((r,i)=>({...r,id:profile.id+'-'+(i+1),style:profile.id}));
 return {rows,errors,accepted:pool.length,empty:pool.filter(r=>!r.applied.length).length};
}
function build(catalog,source,out){
 const read=file=>JSON.parse(readFileSync(file));
 const lib=read(catalog),{sources,names}=read(source),cards=[],stats=[];
 mkdirSync(out,{recursive:true});
 for(const p of profiles21){
  const {rows,...report}=collect(lib,p);
  stats.push(report);
  console.log(p.id,report.accepted,rows.map(r=>r.applied.join(',')).join(' / '));
  for(const row of rows){
   const h=generate(lib,row.input);
   const views=h.walls.map(w=>row.id+'-'+w.index+'.svg');
   h.walls.forEach((w,i)=>writeFileSync(out+'/'+views[i],elevation21(h,w)));
   cards.push({...row,views,log:h.decor.log,colors:h.colors,theme:lib.themes[h.c.theme].name});
  }
 }
 const {materialNames,plans,roofs,decks}=lib;
 writeFileSync(out+'/houses.json',JSON.stringify({cards,stats,sources,names,materialNames,plans,roofs,decks}));
 copyFileSync(new URL('showcase22.html',import.meta.url),out+'/index.html');
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)build(...process.argv.slice(2));

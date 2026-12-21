import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {generate,Constraint,elevation21} from './synth/core.mjs';
import picks from './gallery30-picks.json' with {type:'json'};
import {profiles21} from './synth/styles21.mjs';
import {project24} from './synth/project24.mjs';
import {garden25,link25,snapshot25,restore25} from './synth/project25.mjs';
import {plots,styles,validate} from './synth/yard.mjs';
import {proposals} from './showcase22.mjs';
import {verifySelection,volumeKey,perStyle,nearVolume} from './select30.mjs';

const [catalog,series,out]=process.argv.slice(2);
const lib=JSON.parse(readFileSync(catalog)),{cards}=JSON.parse(readFileSync(series));
const rows=[],seen=new Set(),rejects=new Map();
function checkGarden(h,yard,card){
 try{
  const {style,rows:options,index:chosen}=garden25(h,yard,card);
  validate(options[chosen].plan);
  return style;
 }catch(error){
  if(error.constructor!==Error)throw error;
  rejects.set(error.message,(rejects.get(error.message)??0)+1);
 }
}
function candidate(card,index,attempt,looks){
 const n=card.style*perStyle+index;
 const {material,theme}=looks[(index+attempt)%looks.length];
 const id='p'+card.style+'-'+(index+1),pick=picks[id];
 const input={...card.input,width:pick?.width??9+(n*7+attempt*3)%10*.5,
  depth:pick?.depth??6+(n*3+attempt)%7*.5,
  seed:1000*n+attempt,material,theme,span:Math.min(card.input.span,4.5)};
 const plan=lib.plans[input.plan].name,roof=lib.roofs[input.roof];
 if(rows.some(row=>nearVolume(row,{...input,plan,roof})))return;
 const h=generate(lib,input),key=volumeKey(h);
 if(seen.has(key)||!h.decor.log.some(r=>r.status==='applied'))return;
 const openings=h.walls.reduce((sum,w)=>sum+w.openings.length,0);
 const yard=project24(cards,new URLSearchParams({house:card.id,plot:(n+attempt)%plots.length,
  grade:[0,1,-1][n%3],garden:(n+card.style)%styles.length,front:n%4*90,
  priority:['sun','path','street','view'][index%4]}));
 const style=checkGarden(h,yard,card);
 if(!style)return;
 const hash=link25(snapshot25(input,yard,[.52,.68,1.22]));
 restore25(cards,hash);
 const image=id+'.'+(picks[id]?.preview??'webp');
 if(image.endsWith('.svg'))writeFileSync(out+'/'+image,elevation21(h,h.walls[0]));
 return {id,key,style:card.style,label:card.label,plan,
  floors:input.floors,roof,width:input.width,depth:input.depth,
  material:lib.materials[material].title??lib.materialNames[material],plot:plots[yard.plot].name,
  garden:style.name,grade:yard.grade,openings,href:'../'+hash,image};
}
function choose(profile,index){
 const series=cards.filter(c=>c.style===profile.id&&!c.locked);
 const plans=[...new Set(series.map(c=>c.input.plan))];
 const looks=proposals(profile);
 const first=picks['p'+profile.id+'-'+(index+1)]?.attempt??0;
 for(let attempt=first;attempt<36;attempt++){
  const plan=plans[(index+profile.id+Math.floor(attempt/12))%plans.length];
  const floors=1+(index+profile.id+Math.floor(attempt/6))%2;
  const card=series.find(c=>c.input.plan===plan&&c.input.floors===floors);
  try{
   const row=candidate(card,index,attempt,looks);
   if(row)return row;
  }catch(error){
   if(!(error instanceof Constraint))throw error;
   rejects.set(error.message,(rejects.get(error.message)??0)+1);
  }
 }
}
mkdirSync(out,{recursive:true});
for(const profile of profiles21){
 for(let i=0;i<perStyle;i++){
  const row=choose(profile,i);
  if(row){rows.push(row);seen.add(row.key)}
 }
 console.error(profile.id,rows.length);
}
console.error(Object.fromEntries(rejects));
verifySelection(rows);
writeFileSync(out+'/projects.json',JSON.stringify(rows.map(({key,...row})=>row)));

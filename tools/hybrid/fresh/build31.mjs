import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {profiles21} from './synth/styles21.mjs';
import {link25} from './synth/project25.mjs';
import {plots} from './synth/yard.mjs';
import {protocol31,methods31,rank31,exhibit31} from './synth/rank31.mjs';
import {sample31,search31} from './synth/search31.mjs';

const [catalog,series,out,shard]=process.argv.slice(2);
const read=file=>JSON.parse(readFileSync(file));
const save=(file,data)=>writeFileSync(out+'/'+file+'.json',JSON.stringify(data));
const lib={...read(catalog),houses:read(series).cards};
const modes=['free','fixed'];
const file=(mode,id)=>'pools/'+mode+'-'+id;
mkdirSync(out+'/pools',{recursive:true});

async function collect(mode,style){
 const options={...protocol31,mode,style};
 const base=mode==='fixed'?sample31(lib,style):null;
 const start=performance.now();
 const {pool,rejected}=await search31(lib,base,options);
 const seconds=(performance.now()-start)/1000;
 save(file(mode,style),{options,base,pool,rejected,seconds});
 console.log(mode,style,pool.length,'/',options.budget,seconds.toFixed(2)+'s');
}

function card(row,profile,index){
 const {project,garden,openings,outlets,applied,skipped,score,hits}=row;
 const {plan,floors,roof,width,depth,material}=project.input;
 const {plot,grade}=project.yard;
 const id='a'+profile.id+'-'+(index+1);
 return {id,style:profile.id,label:profile.label,plan:lib.plans[plan].name,roof:lib.roofs[roof],
  floors,width,depth,material:lib.materials[material].title??lib.materialNames[material],
  plot:plots[plot].name,garden,grade,openings,outlets,applied,skipped,score,hits,
  href:'../'+link25(project),image:id+'.webp'};
}

function metrics({rows,missing}){
 const count=fn=>new Set(rows.map(fn)).size;
 return {ids:rows.map(r=>r.id),missing,plans:count(r=>r.project.input.plan),
  roofs:count(r=>r.project.input.roof),drained:rows.filter(r=>r.outlets>0).length,
  windows:rows.reduce((n,r)=>n+r.windows,0)};
}

function summarize(mode,profile){
 const style=profile.id;
 const {options,seconds,pool,rejected}=read(out+'/'+file(mode,style)+'.json');
 const choices=methods31.map(key=>[key,rank31(pool,key,options)]);
 const summary={mode,style,accepted:pool.length,seconds,errors:{}};
 for(const {reason} of rejected)summary.errors[reason]=(summary.errors[reason]??0)+1;
 const methods={};
 for(const [key,selection] of choices){
  summary[key]=metrics(selection);
  methods[key]=selection.rows.map(row=>row.project);
 }
 return {summary,methods,pool};
}

function publish(){
 const experiment=[],report=[],gallery=[],used=new Set();
 for(const profile of profiles21){
  const {summary,methods,pool}=summarize('free',profile);
  report.push(summary,summarize('fixed',profile).summary);
  experiment.push({style:profile.id,label:profile.label,methods});
  // Exhibition has a cross-profile uniqueness rule. Keep it outside the paired comparison.
  const selected=exhibit31(pool.filter(row=>!used.has(row.signature)));
  if(selected.missing)throw Error(profile.label+' · дефицит '+selected.missing);
  selected.rows.forEach((row,i)=>{
   gallery.push(card(row,profile,i));
   used.add(row.signature);
  });
 }
 mkdirSync(out+'/gallery',{recursive:true});
 save('gallery/projects',gallery);
 save('experiment',experiment);
 save('report',report);
 console.log('Галерея',gallery.length,'объёмов',used.size);
}

if(shard==='publish')publish();
else{
 const [part,total]=(shard??'0/1').split('/').map(Number);
 for(const {id} of profiles21.filter(p=>(p.id-1)%total===part))
  for(const mode of modes)await collect(mode,id);
 if(!shard)publish();
}

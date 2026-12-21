import assert from 'node:assert/strict';
import {writeFileSync,readFileSync,mkdirSync} from 'node:fs';
import {load} from '../world33/cases.mjs';
import {inspect} from '../corpus33/candidate.mjs';
import {studio} from '../corpus33/studio.mjs';
import {profiles21} from '../synth/styles21.mjs';
import {refineGrid} from './catalogue.mjs';
import {generate as buildHouse,sheet} from '../synth/core.mjs';
import {hash} from '../pool32.mjs';
import {improve} from '../arch35/improve.mjs';
import {guard} from '../arch35/joint.mjs';
import {checkPlan} from '../arch35/plan.mjs';
import {garage,studioGarage} from '../arch35/garage.mjs';
import {roofReport,roofSvg} from '../arch35/roof.mjs';
import {classify} from './shape.mjs';

const [site,pool,out,part]=process.argv.slice(2);
const {lib}=load(site);
const read=name=>JSON.parse(readFileSync(name+'.json'));
const write=(name,value)=>writeFileSync(name,typeof value==='string'?value:JSON.stringify(value),{flag:'wx'});
const {log}=read(pool+'/selection');

function generate({id,seed,outline}){
 const {row,plan,facade,evidence}=read(pool+'/'+id+'-pick');
 const {style,signature}=row,changed=facade.previous.layout!==facade.selected.layout;
 const {project,audit}=improve(lib,{id,style,signature,changed,evidence},row.project,plan,facade,facade.previousFixed?refineGrid:null);
 assert.deepEqual(guard(audit.base,audit.selected),[]);
 const {observed,row:final}=inspect(lib,project,style,id),h=observed.geometry;
 assert.equal(final.signature,signature);
 assert.equal(classify(h.pts),outline);
 checkPlan(plan,h);
 const dir=out+'/houses/'+id+'/';
 mkdirSync(dir,{recursive:true});
 for(const [k,v] of Object.entries({observed,project,audit,plan}))write(dir+k+'.json',v);
 write(dir+'roof.svg',roofSvg(h));
 if(facade.previousFixed){
  const {fixed,...initial}=row.project.input;
  const {composition,rhythm,order}=project.input;
  const free=buildHouse(lib,{...initial,composition,rhythm,order});
  checkPlan(plan,free);
  write(dir+'free.json',free);
  write(dir+'free.svg',sheet(free));
 }
 write(dir+'sheet.svg',sheet(h));
 const {width,depth,floors}=h.c,roof=roofReport(h,style);
 write(dir+'card.json',{...(facade.previousFixed?{native:true}:{}),id,style,seed,width,depth,floors,scheme:plan.scheme,
  label:profiles21[style-1].label,area:h.storeys.reduce((s,v)=>s+v.area,0),
  outline,roof:roof.label,roofText:roof.explanation,applied:final.applied,material:final.material,
  plot:observed.garden.plot,garden:observed.garden.style,neighbours:final.neighbours,grade:final.grade,
  garage:garage(observed.plan.zones,h.c.seed%4===0),image:'images/'+id+'.webp',signature,hash:hash(project)});
 console.log(id,outline,seed,audit.pick);
}

if(part==='finish'){
 mkdirSync(out+'/studio');
 studio(site,out);
 const html=out+'/studio/index.html';
 writeFileSync(html,studioGarage(readFileSync(html,'utf8')).replaceAll('Галерея 3.3','Галерея 3.7'));
 write(out+'/projects.json',log.map(({id})=>read(out+'/houses/'+id+'/card')));
}else{
 const [i,n]=part.split('/').map(Number);
 log.forEach((v,j)=>{if(j%n===i)generate(v)});
}

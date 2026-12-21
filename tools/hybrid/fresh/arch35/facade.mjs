import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {chooseFacade as choose34,rankFacades as rank34,bestFacade} from '../arch34/facade.mjs';
import {alignRow,mirrorIoU} from '../synth/composition.mjs';
import {houseGrammar} from '../windowRows32.mjs';

// Read the same metric parameters as the Python report, once per builder.
const path=fileURLToPath(new URL('../../../../genfacade/config/guidelines.toml',import.meta.url));
export const rules=JSON.parse(execFileSync('python3',['-c',`
import json,sys,tomllib
with open(sys.argv[1],"rb") as f:
 print(json.dumps({g["id"]:g.get("params") for g in tomllib.load(f)["guideline"]}))
`,path],{encoding:'utf8'}));
const eps=1e-6; // genfacade.schema.EPS
const left=o=>o.u-o.width/2;
function record(pair,ok){
 pair[0]+=Number(ok);
 pair[1]++;
}
function inspect(w,level,out){
 const groups=Map.groupBy(w.openings,o=>Math.floor((o.b+eps)/level));
 for(const row of groups.values()){
  row.sort((a,b)=>left(a)-left(b));
  row.slice(1).forEach((o,i)=>{
   const gap=left(o)-left(row[i])-row[i].width;
   record(out.pier,gap+eps>=rules.pier_min.min);
  });
 }
 for(const o of w.openings.filter(o=>o.kind==='window')){
  const edge=Math.min(left(o),w.length-left(o)-o.width);
  record(out.corner,edge+eps>=rules.window_corner_distance.min);
  const {min,max}=rules.window_vertical_ru,ratio=(o.t-o.b)/o.width;
  record(out.aspect,ratio+eps>=min&&ratio<=max+eps);
 }
}
function cadence(row,tolerance,out){
 const {boxes,steps,pairs}=row;
 if(boxes.length>=2)record(out.aligned,alignRow(boxes,tolerance).kind!=='other');
 for(const [i,d] of steps.entries()){
  if(d===null||!Number.isFinite(steps[i+1]))continue;
  const regular=Math.abs(steps[i+1]-d)<=tolerance+eps;
  record(out.rhythm,regular||pairs.includes(i)||pairs.includes(i+1));
 }
}

export function measureFacade(h){
 const out={corner:[0,0],pier:[0,0],aspect:[0,0],aligned:[0,0],rhythm:[0,0]};
 for(const w of h.walls)inspect(w,h.c.level,out);
 const {rows}=houseGrammar(h,undefined,true);
 for(const row of rows)cadence(row,h.r.axisTolerance,out);
 const openings=h.walls[0].openings;
 const axis=openings.find(o=>o.kind==='entry')?.u??null;
 const mirror=mirrorIoU(openings.filter(o=>o.kind==='window'),axis);
 const [ok,n]=[out.corner,out.pier,out.aspect].reduce(([a,b],[x,y])=>[a+x,b+y]);
 return {...out,failRate:n?(n-ok)/n:null,mirror};
}

const stages=[
 ['доля проверок отступов, простенков и пропорций',c=>c.failRate===null?null:-c.failRate],
 ['ритм окон',({rhythm:[ok,n]})=>n?ok/n:null],
 ['симметрия окон относительно входа',c=>c.mirror],
];

export function rankFacades(rows){
 const {index,blocked}=rank34(rows),loss=[];
 let pool=rows.map((_,i)=>i).filter(i=>!blocked[i].length);
 for(const [label,score] of stages){
  const values=pool.map(i=>score(rows[i].composition35));
  if(!values.every(Number.isFinite))continue;
  const best=Math.max(...values);
  pool=pool.filter((i,j)=>{
   if(values[j]===best)return true;
   loss[i]=label;
   return false;
  });
 }
 return {index:bestFacade(rows,pool),blocked,previous:rows[index],loss};
}
export function chooseFacade(lib,input,plan,projectWindows){
 const measure=h=>({composition35:measureFacade(h)});
 return choose34(lib,input,plan,{measure,rank:rankFacades,projectWindows});
}
